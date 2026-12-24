"""The cases the Rust parity test runs through both implementations
(tests/test_rust_parity.py): for each ported module, a list of
{"fn": name, "args": [...]}, made the same every time (a seeded
random.Random). Each set has ordinary inputs, edge cases and inputs the
code refuses, whose error must be the same too.

Characters in the texts are ones Python 3.11, 3.12 and 3.13 all know, as
rust/src/unicode.rs comes from one Python's tables."""

import copy
import json
import os
import random
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_SCHEMA = {"$file": os.path.join("oncemore", "project.schema.json")}
REQUEST_SCHEMA = {"$file": os.path.join("oncemore", "build-request.schema.json")}

# characters from several scripts, spaces and controls of every kind
ODD = ["", " ", "\t", "\n", "\r\n", "\u3000", "\u00a0", "\u2028", "\x1c", "\x85", "\x00", "\x7f",
       "é", "e\u0301", "さくら", "發表會", "٣", "１２", "Ⅻ", "²", "_", "'", '"', "\\", "🎂", "\ufeff", "\u200d"]


def C(fn, *args):
    return {"fn": fn, "args": list(args)}


def _load(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return json.load(f)


# -- errors, uops, navigation ------------------------------------------------------

def errors_cases(rng):
    out = []
    for path in ["titles[0].source", "(root)", "", "メニュー.buttons[3]"]:
        for code in [None, "", "bad_time", 0, "x"]:
            for params in [{}, {"file": "a.mp4", "n": 3}, {"x": None, "y": [1, 2.5]}]:
                out.append(C("errors.issue", path, "a message", code, params))
    for code in [None, "", "project_not_found", 0, 1]:
        for params in [None, {}, {"file": "p.json"}, {"line": 3, "column": 1.5}]:
            out.append(C("errors.coded", code, params))
    for name in ["OncemoreError", "ProjectError", "MissingToolsError", "ToolFailedError", "Cancelled"]:
        out.append(C("errors.exit_code", name))
    return out


UOP_NAMES = ["next", "prev", "fast_forward", "rewind", "pause", "stop", "search", "menu", "title",
             "audio", "subtitle"]


def uops_cases(rng):
    out = [C(f, None) for f in ("uops.dvd_mask", "uops.bd_mask")]
    for f in ("uops.dvd_mask", "uops.bd_mask"):
        out.append(C(f, []))
        out.append(C(f, list(UOP_NAMES)))
        for n in UOP_NAMES:
            out.append(C(f, [n]))
            out.append(C(f, [n, n]))
        for bad in ["Next", "", "angle", 3, None, "menu "]:
            out.append(C(f, ["menu", bad]))
        for _ in range(60):
            out.append(C(f, rng.sample(UOP_NAMES, rng.randint(1, len(UOP_NAMES)))))
    return out


def _grid_buttons(rng):
    cols, rows = rng.randint(1, 5), rng.randint(1, 5)
    w, h, gap = rng.choice([80, 120, 200]), rng.choice([30, 40, 60]), rng.choice([0, 10, 24])
    out = []
    for r in range(rows):
        for c in range(cols):
            if rng.random() < 0.15:
                continue
            x, y = 60 + c * (w + gap), 60 + r * (h + gap)
            out.append([f"b{r}{c}", [x, y, x + w, y + h], {}])
    return out


def navigation_cases(rng):
    out = [C("navigation.compute", []),
           C("navigation.compute", [["only", [0, 0, 10, 10], {}]]),
           C("navigation.compute", [["a", [0, 0, 10, 10], None], ["b", [0, 0, 10, 10], None]]),
           C("navigation.compute", [["a", [0, 0, 10, 10], {"up": "z", "x": 1}],
                                    ["a", [20, 0, 30, 10], {"left": None}],
                                    ["c", [0, 20, 10, 30], {"down": 7}]])]
    for _ in range(300):
        kind = rng.random()
        if kind < 0.4:
            buttons = _grid_buttons(rng)
        else:
            buttons = []
            for i in range(rng.randint(1, 14)):
                x, y = rng.randint(0, 600), rng.randint(0, 400)
                w, h = rng.randint(1, 200), rng.randint(1, 120)
                if rng.random() < 0.3:
                    x, y, w, h = x + 0.5, y + 0.25, w * 1.5, h + 0.75
                buttons.append([f"b{i}", [x, y, x + w, y + h], {}])
        for b in buttons:
            if rng.random() < 0.1:
                b[2] = {rng.choice(["up", "down", "left", "right"]): rng.choice([b[0] for b in buttons])}
        out.append(C("navigation.compute", buttons))
    return out


# -- schemalite ----------------------------------------------------------------------

SAMPLES = {
    "^#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$": ["#FFD400", "#ffd40080", "#FFF", "FFD400", "#GGGGGG", "#FFD400\n"],
    "^#[0-9A-Fa-f]{6}$": ["#101820", "#10182", "#1018200"],
    "^([0-9]+:){0,2}[0-9]+(\\.[0-9]+)?$": ["1:02:03.5", "90", "1:2:3:4", "01:00", "1.", ".5", "1:30\n"],
    "^[0-9]+(\\.[0-9]+)?[kKmM]?$": ["192k", "5.5M", "8000000", "5.5", "k", "5.5G"],
    "^[a-z]{2}$": ["ja", "en", "jpn", "JA", "j"],
    "^[0-9]{1,2}:[0-5][0-9]:[0-5][0-9](\\.[0-9]{1,3})?$": ["1:00:00", "00:59:59.999", "1:60:00", "100:00:00"],
}
ACTIONS = ["menu:main", "menu:main:b2", "title:t1", "chapter:t1:2", "chapter:t1:0", "playall",
           "playlist:p1", "audio:2", "audio:33", "subtitle:off", "subtitle:4", "lastmenu", "stop",
           "commands:c1", "page:next", "page:3", "resume", "fp", "title_key", "menu:" + "m" * 113,
           "menu:" + "m" * 114, "title:" + "t" * 100, "title:" + "t" * 101, "menu:", "auto", "t1:2",
           "t1:1-3", "x:1", "angle:2", "angle:9", "angle:10"]


def _deref(root, node):
    if "$ref" in node:
        target = root
        for part in node["$ref"][2:].split("/"):
            target = target[part]
        merged = dict(target)
        merged.update({k: v for k, v in node.items() if k != "$ref"})
        return merged
    return node


def _instance(root, schema, rng, depth=0):
    """A value made from a schema: mostly valid, sometimes not."""
    schema = _deref(root, schema)
    for kw in ("anyOf", "oneOf"):
        if kw in schema:
            rest = {k: v for k, v in schema.items() if k != kw}
            branch = dict(rng.choice(schema[kw]))
            branch.update({k: v for k, v in rest.items() if k not in branch})
            return _instance(root, branch, rng, depth)
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return rng.choice(schema["enum"])
    t = schema.get("type", rng.choice(["string", "integer", "object"]))
    if isinstance(t, list):
        t = rng.choice(t)
    if t == "object":
        props = schema.get("properties", {})
        out = {}
        for k in schema.get("required", []):
            if k in props:
                out[k] = _instance(root, props[k], rng, depth + 1) if depth < 6 else None
        for k, sub in props.items():
            if k not in out and rng.random() < (0.5 if depth < 3 else 0.15) and depth < 6:
                out[k] = _instance(root, sub, rng, depth + 1)
        return out
    if t == "array":
        if depth >= 6:
            return []
        lo = schema.get("minItems", 0)
        n = rng.choice([lo, lo, lo + 1, lo + 2, lo + 3])
        return [_instance(root, schema.get("items", {"type": "string"}), rng, depth + 1) for _ in range(n)]
    if t == "string":
        p = schema.get("pattern")
        if p in SAMPLES:
            return rng.choice(SAMPLES[p][:3] if rng.random() < 0.8 else SAMPLES[p])
        if p:
            return rng.choice(ACTIONS)
        lo = schema.get("minLength", 0)
        return rng.choice(["Title", "さくら幼稚園", "a", "", "x" * max(lo, 1), "menu 1"])
    if t in ("integer", "number"):
        lo, hi = schema.get("minimum", 0), schema.get("maximum", lo_hi_default(schema))
        v = rng.uniform(lo, hi) if t == "number" else rng.randint(int(lo), int(hi))
        return round(v, 3) if t == "number" else v
    if t == "boolean":
        return rng.random() < 0.5
    return None


def lo_hi_default(schema):
    return schema.get("minimum", 0) + 100


BAD_VALUES = [None, True, False, 0, -1, 1.5, -0.0, float("nan"), float("inf"), float("-inf"), 10 ** 30,
              -(10 ** 30), 10 ** 400, "", "x", "さくら", "1:2:3:4", [], [1, "a"], {}, {"x": 1}, 2 ** 63, 1e300]


def _paths(v, here=()):
    yield here
    if isinstance(v, dict):
        for k, x in v.items():
            yield from _paths(x, here + (k,))
    elif isinstance(v, list):
        for i, x in enumerate(v):
            yield from _paths(x, here + (i,))


def _mutate(v, rng):
    v = copy.deepcopy(v)
    paths = [p for p in _paths(v) if p]
    if not paths:
        return v
    p = rng.choice(paths)
    parent = v
    for k in p[:-1]:
        parent = parent[k]
    k = p[-1]
    roll = rng.random()
    if roll < 0.55:
        parent[k] = rng.choice(BAD_VALUES)
    elif roll < 0.75 and isinstance(parent, dict):
        del parent[k]
    elif roll < 0.9 and isinstance(parent, dict):
        parent[rng.choice(["unknown", "Title", "", "über", "id "])] = rng.choice(BAD_VALUES)
    elif isinstance(parent, list):
        parent.append(copy.deepcopy(parent[k]))
    else:
        parent[k] = copy.deepcopy(parent)
    return v


SMALL_SCHEMAS = [
    {"const": 1}, {"const": True}, {"const": [1, {"a": None}]}, {"const": "x'y"}, {"const": 1.5},
    {"enum": [1, "1", True, None, 2.5, [1], {"a": 1}, "it's", 'say "hi"', "é\n"]},
    {"type": ["integer", "string"], "minimum": 2, "maximum": 7.5, "minLength": 2, "maxLength": 3.0},
    {"type": "number", "minimum": -0.5, "maximum": 1e16},
    {"type": "number", "minimum": 1e-05, "maximum": 1e300},
    {"type": "array", "minItems": 2, "maxItems": 3, "items": {"type": "integer", "maximum": 9}},
    {"type": "object", "maxProperties": 2, "propertyNames": {"pattern": "^[a-z]+$", "maxLength": 3},
     "additionalProperties": {"type": "integer"}},
    {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a", "b"],
     "additionalProperties": False},
    {"oneOf": [{"type": "integer"}, {"type": "number", "minimum": 2}]},
    {"oneOf": [{"type": "string"}, {"type": "integer"}]},
    {"anyOf": [{"type": "string", "pattern": "^a"}, {"type": "string", "pattern": "b$"}]},
    {"anyOf": [{"type": "object", "required": ["time"]}, {"type": "number"}]},
    {"anyOf": [{"type": "string"}]},
    {"anyOf": [{"type": "object", "properties": {"x": {"type": "integer"}}, "required": ["x", "y"]},
               {"type": "object", "required": ["z"]}]},
    {"$defs": {"n": {"type": "integer", "minimum": 0}, "a~b/c": {"type": "string"}},
     "properties": {"n": {"$ref": "#/$defs/n", "maximum": 5}, "s": {"$ref": "#/$defs/a~0b~1c"}}},
    {"type": "string", "pattern": "x$"}, {"type": "string", "pattern": "x\\$"},
    {"type": "integer"}, {"type": "boolean"}, {"type": "null"}, {"type": "array"}, {},
]
SMALL_VALUES = [None, True, False, 0, 1, 1.0, 2, 7, 7.5, 8, -1, -0.5, 1.5, 1e16, 1e17, 1e-6, float("nan"),
                float("inf"), 10 ** 20, -(10 ** 20), 2 ** 63, 10 ** 400, "", "a", "ab", "abc", "abcd",
                "1", "x", "ax", "x\n", "b", "ab\nb", "x$", "é", "さくら", [], [1], [1, 2], [1, 2, 3],
                [1, "a", 10], [1, 2, 3, 4], {}, {"a": "x"}, {"a": 1}, {"a": "x", "b": 2},
                {"abcd": 1, "B": 2.5}, {"x": 1}, {"x": "1", "y": 2}, {"z": 0}, {"time": 1},
                {"n": 3, "s": "t"}, {"n": 9, "s": 1}, {"n": -1.5}, [1, {"a": None}], [1.0, {"a": None}],
                [True, {"a": None}], "x'y", "1"]


def schemalite_cases(rng):
    out = []
    root = _load("oncemore", "project.schema.json")
    basic = _load("examples", "basic", "project.oncemore.json")
    batch = _load("examples", "batch", "project.oncemore.json")
    request = _load("examples", "request", "request.json")
    out += [C("schemalite.validate", basic, PROJECT_SCHEMA), C("schemalite.validate", batch, PROJECT_SCHEMA),
            C("schemalite.validate", request, REQUEST_SCHEMA)]
    for v in BAD_VALUES + [{"disc": {}}, {"titles": []}]:
        out.append(C("schemalite.validate", v, PROJECT_SCHEMA))
    for base in (basic, batch):
        for _ in range(250):
            m = base
            for _ in range(rng.randint(1, 3)):
                m = _mutate(m, rng)
            out.append(C("schemalite.validate", m, PROJECT_SCHEMA))
    for _ in range(80):
        out.append(C("schemalite.validate", _mutate(request, rng), REQUEST_SCHEMA))
    for _ in range(500):
        made = _instance(root, root, rng)
        if rng.random() < 0.6:
            made = _mutate(made, rng)
        out.append(C("schemalite.validate", made, PROJECT_SCHEMA))
    for schema in SMALL_SCHEMAS:
        for v in SMALL_VALUES:
            out.append(C("schemalite.validate", v, schema))
    return out


# -- navscript -----------------------------------------------------------------------

SCRIPTS = [
    "play stop;", " play stop;", "# the second press plays title B\n$n += 1;\nif ($n >= 2) { $n = 0; play title:t2; }\nelse play menu:main;",
    "$a = audio; button = 2048; play title:t1;", "$n -= 1; play stop;",
    "$r = random(1); if ($r == 1) play title:t1; else play title:t2;",
    "$r = random(6) + 1 * 2; $s = $r; $s -= audio; play stop;", "$v{k} = 1;",
    "$x += random(3); play stop;", "$x /= 0; play stop;", "$x = $x * 3; button = $x; play stop;",
    "$x = $y % 0; play stop;", "$x = $y + $x; play stop;", "$x = 'JA'; play stop;",
    "$x = 'jpn'; play stop;", "$x = 1 play stop;", "$x = 70000; play stop;", "$x = g3; play stop;",
    "$x = s24; play stop;", "$z -= 1; play stop;", "audio += 1; play stop;", "audio = 1 + $x; play stop;",
    "audio = 9; play stop;", "audio_language = 'ja'; play stop;", "button = 3; play stop;",
    "g3 = 1; play stop;", "if ($a == 1 and $b == 1 or $c == 1) play stop; else play stop;",
    "if ($a == 1) play stop;", "if ($a == 1) { play stop; $b = 1; } else play stop;",
    "if ($r == 3 and audio != 1) play stop; else play playall;", "if ('ja' == 'en') play stop; else play stop;",
    "if ((g8 == 3) and (audio != 1)) { stop } else { playall }", "if (1 == 2) play stop; else play stop;",
    "if (audio == 0) play menu:main; else play subtitle:off; play stop;",
    "if (audio_language == 'ja') play title:t2; else play title:t1;",
    "if (random(3) == 1) play stop; else play stop;", "if (region == 1) play title:t1; else play title:t2;",
    "play audio:1;", "play audio:2; $r = random(3) + audio; audio = $r; play stop;", "play audio:x;",
    "play chapter:t1;", "play lastmenu;", "play menu:nope;", "play resume;", "play stop; $x = 1;",
    "play", "", "   ", "# only a comment", "$r = region & 2; if ($r != 0 or menu_language == 'en') play stop; else play menu:m;",
    "$r = s20 & 1; if ($r == 1) play title:t1; else play stop;",
    "if (s13 <= 4 and subtitle_language != 'fr') play title:t2; else play stop;",
    "$x = random(65535); $y = random(0); play stop;", "$x = random(65536); play stop;",
    "$x = random(n); play stop;", "$x = 1 + random(3); play stop;", "$x = 5; $x = 3 - $x; play stop;",
    "$x = 65535; $x += 1; play stop;", "$x = 0; $x -= 1; play stop;", "$x = 300 * 300; play stop;",
    "$x = 7 / 2; $y = 7 % 3; $z = 6 & 3 | 8 ^ 1; play stop;", "$x = 00012; play stop;",
    "$x = ٣; play stop;", "$x = s٢; play stop;", "$naïve = 1; play stop;", "$_ = 1; play stop;",
    "$1x = 1; play stop;", "subtitle = 64; angle = 1; angle = 10; play stop;",
    "subtitle = 128; play stop;", "button = 1024; button = 36864; play stop;", "button = 37888; play stop;",
    "audio = audio; play stop;", "audio = s1; play stop;", "audio -= 1; play stop;",
    "if ($a == 1 && $b == 2 || $c == 3) play stop; else play stop;",
    "if (($a == 1 && $b == 2) || $c == 3) play stop; else play stop;",
    "if ($a == 1 || ($b == 2 && $c == 3)) play stop; else play stop;",
    "if ($a) play stop; else play stop;", "if ($a = 1) play stop; else play stop;",
    "if ($a == 1) { } else play stop;", "if ($a == 1) { play stop; } else { }",
    "if ($a == 1) { play stop; } else { play title:t1; } play stop;",
    "if ($a == 1) { if ($b == 2) play stop; else play playall; } else play lastmenu;",
    "if ($a == 1) play audio:2; else play stop;", "{ play stop; }", "play stop", "play stop;;",
    "jump title 1;", "call menu;", "$x = jump; play stop;", "@", "$x = 1; play title:t1:2;",
    "play chapter:t1:0;", "play chapter:t1:12;", "play audio:9;", "play subtitle:33;",
    "play subtitle:32;", "play menu:main:b1;", "play menu:" + "m" * 114 + ";", "play title:" + "t" * 100 + ";",
    "play playlist:p-1_x;", "play playall extra;", "play title:t1 ; # done", "play title:t1; # done\n",
    "$x = 1 + 2 + 3 + 4 - 5; play stop;", "$x = $y + 1 - $z * 2; play stop;",
    "$x = $y + $x; play stop;", "$x = $y + random(2); play stop;", "s0 = 1; play stop;",
    "menu_language = 1; play stop;", "if (1 == $a) play stop; else play stop;",
    "if (s23 == 0) play stop; else play stop;", "if (s24 == 0) play stop; else play stop;",
    "if (g1 == 0) play stop; else play stop;", "if ($a == ) play stop;", "if $a == 1 play stop;",
    "$x = 99999999999999999999999; play stop;", "$x = " + "1" * 4301 + "; play stop;", "$x = random(99999999999999999999); play stop;",
    "$x = 1;\tplay\u3000stop;", "$x = 1;\x1cplay stop;", "$x = 1;\u2028play stop;",
    "play stop; # 'quoted' \"too\"", "$x = 'ab' + 'cd'; play stop;", "$x = 'a'; play stop;",
    "$é = 1; play stop;", "$x == 1; play stop;", "$x <= 1; play stop;", "$x = 1 < 2; play stop;",
    "if ($x == 1 and) play stop;", "if ($x == 1 or $y) play stop; else play stop;",
    "$x = 1; $x = $x; play stop;", "$x = (1); play stop;", "play menu:main:b1:c;",
    "play chapter:t1:2:3;", "if ($x == 1) play stop else play stop;", "if ($x == 1) play stop; else",
    "if ($x == 1) play stop; else {", "if ($x == 1", "$x", "$x =", "$x = 1", "$x = 1;",
    "audio", "audio =", "random(3);", "'ja';", "3;", ";", "}", "else play stop;",
]

WORDS = ["$a", "$b", "$x", "audio", "subtitle", "angle", "button", "region", "s3", "s20", "g2", "random",
         "if", "else", "play", "and", "or", "menu:main", "title:t1", "chapter:t1:2", "audio:2",
         "subtitle:off", "stop", "playall", "lastmenu", "0", "1", "2", "1024", "65535", "70000", "'ja'",
         "=", "+=", "-=", "*=", "/=", "%=", "==", "!=", "<", "<=", ">", ">=", "+", "-", "*", "/", "%", "&",
         "|", "^", "&&", "||", "(", ")", "{", "}", ";", ";", ";", "jump", "#", "\n"]


def _expr(rng):
    vals = ["$a", "$b", "$c", "audio", "subtitle", "angle", "button", "s20", "region", "audio_language",
            str(rng.randint(0, 9)), str(rng.choice([0, 1, 2, 3, 255, 1024, 65535])), "'ja'"]
    out = rng.choice(vals + ["random(%d)" % rng.randint(1, 9)])
    for _ in range(rng.randint(0, 3)):
        out += f" {rng.choice(['+', '-', '*', '/', '%', '&', '|', '^'])} {rng.choice(vals)}"
    return out


def _cond(rng, depth=0):
    vals = ["$a", "$b", "audio", "subtitle", "button", "s3", "region", "menu_language"]
    rights = vals + ["1", "2", "0", "1024", "'ja'"]

    def one():
        return f"{rng.choice(vals)} {rng.choice(['==', '!=', '<', '<=', '>', '>='])} {rng.choice(rights)}"
    n = rng.randint(1, 3)
    if n == 1:
        return one()
    j = rng.choice([" and ", " or ", " && ", " || "])
    return j.join(one() if depth or rng.random() < 0.8 else f"({_cond(rng, 1)})" for _ in range(n))


LEAVES = ["menu:main", "title:t1", "chapter:t1:3", "playlist:p", "playall", "lastmenu", "stop"]
STAYS = ["audio:2", "subtitle:off", "subtitle:3"]


def _stmts(rng, depth=0, leave=True):
    out = []
    for _ in range(rng.randint(0, 3)):
        r = rng.random()
        if r < 0.5:
            target = rng.choice(["$a", "$b", "$c"])
            op = rng.choice(["=", "=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^="])
            out.append(f"{target} {op} {_expr(rng) if op == '=' else rng.choice(['1', '2', '$b', 'audio', '0'])};")
        elif r < 0.65:
            out.append(f"{rng.choice(['audio', 'subtitle', 'angle', 'button'])} = "
                       f"{rng.choice(['0', '1', '2', '7', '64', '1024', '2048', '$a', '9'])};")
        elif r < 0.75:
            out.append(f"play {rng.choice(STAYS)};")
        elif depth < 2:
            out.append(f"if ({_cond(rng)}) {{ {_stmts(rng, depth + 1, False)} }}"
                       + (f" else {{ {_stmts(rng, depth + 1, False)} }}" if rng.random() < 0.5 else ""))
    if leave:
        if rng.random() < 0.3 and depth < 2:
            out.append(f"if ({_cond(rng)}) {{ {_stmts(rng, depth + 1)} }} else {{ {_stmts(rng, depth + 1)} }}")
        else:
            out.append(f"play {rng.choice(LEAVES)};")
    return " ".join(out)


def _env(rng):
    env = {"seed": rng.randint(1, 50)}
    if rng.random() < 0.8:
        env["vars"] = {v: rng.choice([0, 1, 2, 3, 7, 100, 65535]) for v in rng.sample(["a", "b", "c"], rng.randint(0, 3))}
    if rng.random() < 0.8:
        env["registers"] = {r: rng.choice([0, 1, 2, 64, 1024, 2048]) for r in
                            rng.sample(["audio", "subtitle", "angle", "button"], rng.randint(0, 4))}
    if rng.random() < 0.7:
        env["params"] = [rng.choice([0, 1, 2, 4, 26209, 25966, 8]) for _ in range(24)]
    return env


def navscript_cases(rng):
    out = []
    for text in SCRIPTS:
        for _ in range(3):
            out.append(C("navscript.script", text, _env(rng)))
    for _ in range(700):
        out.append(C("navscript.script", _stmts(rng), _env(rng)))
    for _ in range(500):
        text = " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 14)))
        if rng.random() < 0.3:
            text += " " + rng.choice(ODD) + " play stop;"
        out.append(C("navscript.script", text, _env(rng)))
    # (numbers of many digits, refused before int() since 1.6.25, §397)
    for num in ["65535", "065535", "65536", "99999", "100000", "0000000000065535", "0" * 30,
                "1" * 12, "1" * 13, "9" * 4301, "٦٥٥٣٥", "٦٥٥٣٦٠", "0" * 7 + "١"]:
        out.append(C("navscript.script", f"$x = {num}; play stop;", {"seed": 1}))
        out.append(C("navscript.script", f"$r = random({num}); play stop;", {"seed": 1}))
        out.append(C("navscript.script", f"$x = {num} $; play stop;", {"seed": 1}))
    for p in ["s0", "s23", "s24", "s023", "s0023", "s" + "0" * 20 + "7", "s100", "s99999999999",
              "s999999999999", "s" + "9" * 4400, "s٢٣", "s٢٤"]:
        out.append(C("navscript.script", f"$x = {p}; play stop;", {"seed": 1, "params": list(range(24))}))
    return out


# -- project ------------------------------------------------------------------------

FPS = [[30000, 1001], [25, 1], [24000, 1001], [24, 1], [50, 1], [60000, 1001], [30, 1], [26, 1],
       [24.5, 1], [49, 2], [30000.0, 1001]]
TIMES = [0, 0.0, 1, 1.5, 59.999, 60, 3599.9995, 3600, 0.0005, 0.0015, 0.0025, 1e-7, -0.0, -0.0004,
         -0.0005, -1, -1.5, 86400 * 3, 1e12, 123456.789, True, False, float("nan"), float("inf"),
         float("-inf"), 2.5e-4, 7.0005]
TIME_TEXTS = ["0", "00", "1:30", "01:02:03", "1:02:03.456", "1:60", "1:59.9999", "2:00:60", "1:2:3:4",
              "", " 90 ", "\u300090\u3000", "\t1:00\n", "1.", ".5", "1.5.5", "-1", "+1", "１２", "٣",
              "1:30\n", "99999999999999999999", "9" * 400, "0:0:0", "a", "1_0", "1e3", "60:00", "0:60"]


def project_cases(rng):
    out = []
    for v in TIMES + TIME_TEXTS + [None, [1], {"a": 1}, 10 ** 20, 10 ** 400, -(10 ** 20),
                                   "9" * 308, "9" * 309, "9" * 309 + ".5", "1:" + "9" * 400,
                                   "9" * 307 + ":00", "9" * 40, "9" * 41, " " + "9" * 400 + " ",
                                   "1" + "0" * 4400]:
        out.append(C("project.parse_time", v))
    for v in TIMES + [10 ** 15, 2 ** 62 // 1000, -3600, 0.0004999, 0.0005, 0.0015, 2.5, 3.5,
                      1e17, 1e20, 1e40, -1e40, 1e300, 1.7976931348623157e308, -1.7976931348623157e308,
                      1.7e305, 10 ** 30, -(10 ** 30), 10 ** 305, 10 ** 400, 2 ** 63, -(2 ** 63) - 1]:
        out.append(C("project.format_time", v))
    for _ in range(300):
        out.append(C("project.format_time", round(rng.uniform(-10, 100000), rng.randint(0, 6))))
    for fps in FPS + [[1, 0], [1.0, 0], [0, 1], [-25, 1]]:
        out.append(C("project.gop_limits", fps))
    for _ in range(400):
        fps = rng.choice(FPS[:7])
        frames = sorted(rng.sample(range(0, 3000), rng.randint(0, 12)))
        if rng.random() < 0.2:
            frames = [rng.randint(-50, 3000) for _ in range(rng.randint(1, 8))]
        if rng.random() < 0.3:
            frames = [f for f in range(0, 300, rng.randint(1, 40))]
        out.append(C("project.keyframe_plan", frames, fps))
    for fps in FPS + [[1, 0]]:
        for t in TIMES:
            out.append(C("project.frame_at", t, fps))
    for _ in range(300):
        out.append(C("project.frame_at", round(rng.uniform(0, 7200), rng.randint(0, 6)), rng.choice(FPS)))
    for _ in range(300):
        n = rng.randint(1, 6)
        chapters = sorted(rng.choice([rng.uniform(0, 600), float(rng.randint(0, 600)), rng.randint(0, 600)])
                          for _ in range(n))
        k = rng.randint(-n - 1, n)
        offset = rng.choice([1.0, 1, 0, 2, 0.5, 3.25, -1.0, float("nan")])
        end = rng.choice([None, None, 700.0, 5, 0.0, chapters[-1], float("inf")])
        out.append(C("project.thumb_time", chapters, k, offset, end))
    for _ in range(300):
        chapters = sorted(round(rng.uniform(0, 3600), rng.randint(0, 6)) for _ in range(rng.randint(0, 10)))
        if rng.random() < 0.3:
            chapters = [0.0] + chapters
        out.append(C("project.chapter_points", chapters, rng.choice(FPS[:7])))
    for v in [192000, 0, -5, 1.9, -1.9, 1e20, float("nan"), float("inf"), True, None, [1], "192k", "192K",
              "5.5M", "5.5m", " 8000000 ", "\u30008M", "0.0005k", "2.5k", "3.5k", "1.5", "k", "5.5G", "5.5 M",
              "-1k", "1e3", "١٢k", "", "9" * 400, "9" * 300 + "M", "123456789012345678901234567890",
              10 ** 25, "9" * 303 + "k", "9" * 309, "9" * 40 + ".5M", " " + "1" * 320 + "K "]:
        out.append(C("project.parse_bitrate", v))
    for _ in range(100):
        out.append(C("project.parse_bitrate", f"{rng.randint(0, 99999)}.{rng.randint(0, 999)}{rng.choice('kKmM ')}".strip()))
    for s in ACTIONS + ["chapter:t1:x", "chapter:t1", "chapter:", "chapter:t:1:2", "chapter:t1: 3 ",
                        "chapter:t1:+3", "chapter:t1:-3", "chapter:t1:1_000", "chapter:t1:٣",
                        "chapter:t1:" + "9" * 30, "audio:", "audio:x", "audio:1.5", "subtitle:Off",
                        "menu:a:b:c", "menu::b", "stop:", "", ":", "playall:x", "title", "title:a:b",
                        "audio: 2", "audio:２", "chapter:t1:" + "1" * 4301, "chapter:t1:\u00a03",
                        "chapter:t1:9999", "chapter:t1:10000", "chapter:t1:0999", "chapter:t1:00001",
                        "chapter:t1:x" * 3, "chapter:t1:12345", "chapter:t1:abcde",
                        "angle:", "angle:x", "angle:0", "angle: 3", "angle:off", "angle:1:2", "angle:٣"]:
        out.append(C("project.parse_action", s))
    for mid in ["main", "chapters_t1_1", "", "メニュー"]:
        for n in [1, 2, 10, 1.0, 2.0, True, 0, -1]:
            out.append(C("project.page_id", mid, n))
    for fmt in ["dvd", "bluray", "avchd", "web", ""]:
        out.append(C("project.limits", fmt))
    schema = _load("oncemore", "project.schema.json")
    out.append(C("project.input_limits", PROJECT_SCHEMA))
    for change in [("titles", 5), ("audio_tracks", 4), ("audio_tracks", 100), ("chapters", 50),
                   ("chapters", 5000.5), ("titles", 99), ("menu_buttons", 3), ("angles", 3),
                   ("angles", 100), ("angles", 300)]:
        s = copy.deepcopy(schema)
        where = {"titles": s["properties"]["titles"], "audio_tracks": s["$defs"]["title"]["properties"]["audio_tracks"],
                 "chapters": s["$defs"]["title"]["properties"]["chapters"],
                 "menu_buttons": s["$defs"]["menu"]["properties"]["buttons"],
                 "angles": s["$defs"]["title"]["properties"]["angles"]}[change[0]]
        where["maxItems"] = change[1]
        out.append(C("project.input_limits", s))
    s = copy.deepcopy(schema)
    del s["$defs"]["title"]["properties"]["angles"]["maxItems"]
    out.append(C("project.input_limits", s))
    s = copy.deepcopy(schema)
    del s["$defs"]["menu"]
    out.append(C("project.input_limits", s))
    for _ in range(150):
        durations = [rng.choice([None, 0, 0.0, 1, 2.5, rng.uniform(0, 100), 1 / 3, 0.1]) for _ in range(rng.randint(0, 8))]
        out.append(C("project.clip_starts", durations))
        clips = [{"source": f"c{i}.mp4", "duration": d, "still": rng.random() < 0.2,
                  "start": rng.choice([0.0, 0, 1.5, 10])} for i, d in enumerate(durations)]
        title = {"source": "t.mp4", "clips": clips}
        for _ in range(3):
            out.append(C("project.source_at", title, rng.choice([0, 0.0, 1, 2.5, rng.uniform(0, 300), 1e-7, 1000])))
    for _ in range(200):
        buttons = []
        for _ in range(rng.randint(0, 6)):
            start = rng.choice([0.0, 0.0, 1.0, 2.5, 3.0, round(rng.uniform(0, 20), 2)])
            end = rng.choice([None, None, start + 1.0, start + 2.5, 20.0, start, -0.0])
            buttons.append({"start": start, "end": end})
        out.append(C("project.button_times", buttons))
        out.append(C("project.button_stretches", buttons))
    texts = ["Chapter 1", "  two  words  ", "a\nb", "a\r\nb", "a\rb", "a\tb\vc\fd", "x\x1cy\x1dz\x1ew",
             "a\x85b", "a\u2028b\u2029c", "\n\n", "", "第1話\n第2話\n第3話", " \n first \n\n second \n third ",
             "a\r\n\r\nb", "\u3000全角\u3000", "\x1f\x1c", "one", None, 3, ["x"]]
    for t in texts + [rng.choice(ODD) + rng.choice(texts[:16]) + rng.choice(ODD) for _ in range(100)]:
        out.append(C("project.one_line", t))
        out.append(C("project.picture_label", t))
    for w in [720, 1920, 1280, 0, 1, 15, 25, 35, 5, 125, 720.0, 1e6, -720, 2.5]:
        out.append(C("project.safe_margin", w))
        out.append(C("project.heading_y", w))
    for h in [480, 576, 1080, 720, 0, 100]:
        for ns in [26, 32, 20.5, 0]:
            for tall in [1.45, 1, 2, 1.6, 1.4]:
                out.append(C("project.nav_row", h, ns, tall))
    for per in list(range(0, 14)) + [6.0, True, "6", None]:
        for w, h in [(720, 480), (720, 576), (1920, 1080), (1280, 720)]:
            out.append(C("project.chapter_grid", {"per_page": per, "width": w, "height": h}))
    for _ in range(600):
        w, h = rng.choice([(720, 480), (720, 576), (1920, 1080), (1280, 720), (352, 240), (640, 360)])
        kw = {"per_page": rng.randint(1, 12), "width": w, "height": h}
        if rng.random() < 0.4:
            kw["margin"] = rng.choice([None, 0, 12, 84, 200, 300, 400])
        if rng.random() < 0.5:
            kw["label_size"] = rng.choice([22, 16, 30, 40, 60, 22.5, 90])
        if rng.random() < 0.4:
            kw["heading_size"] = rng.choice([32, 20, 48, 64, 33.5, 120])
        if rng.random() < 0.3:
            kw["nav_size"] = rng.choice([26, 20, 40, 26.5])
        if rng.random() < 0.3:
            kw["lines"] = rng.choice([1, 2, 3])
            kw["line_pitch"] = rng.choice([None, 0, 30, 41.5, 60])
        if rng.random() < 0.3:
            kw["tall"] = rng.choice([1.45, 1.6, 1.2, 2, 1.8])
        if rng.random() < 0.2:
            kw["labels"] = False
        out.append(C("project.chapter_grid", kw))
    return out


def typeset_cases(rng):
    out = []
    texts = ["Hello world, this is a menu text", "さくら幼稚園の発表会です。みんながんばりました！",
             "「かぎかっこ」の中、（括弧）も。", "a verylongwordthatdoesnotfit at all", "two\nlines here",
             "   spaced   out   ", "", "ー長音で始まる", "っ小さい", "日本語 and English 混ざり",
             "100%の力で", "「", "」」」」", "ab", "a b c d e f g h", "\n\n", "x\n", " lead",
             "end ", "한국어 텍스트 줄바꿈", "𠮷野家で🎂を", "﹁縦書き﹂"]
    for t in texts:
        for m in ["len", "wide2"]:
            for w in [None, 0, -3, 1, 2, 3, 5, 8, 12, 20, 100, 7.5]:
                out.append(C("typeset.wrap", t, m, w))
    alphabet = list("abcde 、。「」（）ーっ日本語文字列%") + [" ", " ", "\n"]
    for _ in range(500):
        t = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 40)))
        out.append(C("typeset.wrap", t, rng.choice(["len", "wide2"]), rng.choice([1, 2, 3, 4, 6, 9, 15, 2.5])))
    for ch in ["a", "あ", "語", "한", "ｱ", "︐", "\u2e80", "\u9fff", "\ua000", "\U00020000", "\U0003ffff",
               "\U00040000", "\ufe30", "\ufe50", " "]:
        out.append(C("typeset.wide", ch))
    return out


# -- build_project ----------------------------------------------------------------------
#
# A case is the project's JSON and the facts the build gets from the computer
# (tests/rust_parity_cli.py says what they are). Numbers stay within 64 bits:
# past them the Rust model raises NotPorted where Python goes on (or, for a
# number past a float's range, raises OverflowError: DECISIONS §398).

FLOAT_SUM = "neumaier" if sys.version_info >= (3, 12) else "plain"

# a recorded menu font: advances in units of 1000 per em, a few kerned pairs
FONT = {"upem": 1000, "default": 1000, "extent": [0.95, 0.25], "line_height": 1.25,
        "advances": {**{c: 520 + (ord(c) * 37) % 180 for c in
                        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"},
                     " ": 250, ".": 240, "…": 800, "(": 300, ")": 300, "/": 320, "-": 330, ":": 240},
        "kern": {"AV": -80, "VA": -80, "To": -60, "Ty": -50, "Wa": -40}}

LONG_NAMES = ["Opening", "第一部 さくら組の発表会", "An unusually long chapter name that will not fit on one line",
              "Finale — everyone on stage", "שלום עולם", "مرحبا بالعالم", "Intermission\nand more",
              "ABCDEFGHIJKLMNOPQRSTUVWXYZ ABCDEFGHIJKLMNOPQRSTUVWXYZ", "x", "", "Part 1: The Beginning (rehearsal)",
              "Part 1: The Beginning (performance)", "Part 1: The Beginning (curtain call)"]

RICH = {
    "version": 1,
    "disc": {
        "label": "Recital 2026 さくら", "standard": "NTSC", "aspect": "16:9", "target": "DVD9",
        "theme": {"highlight_color": "#00FF00", "font_size": 30, "highlight_style": "underline"},
        "chapter_menu": {"chapters_per_page": 8, "label_size": 22, "next_label": "More",
                         "page_format": " {p} of {pages}", "label_format": "Scene {n:02d}"},
        "subtitle_style": {"size": 28, "margin": 40},
        "audio": {"codec": "ac3", "loudness": -24},
        "thumbnail_offset": 2.5,
    },
    "titles": [
        {"id": "t1", "name": "First part\nof the show", "source": "media/a.mp4",
         "chapters": [0, {"time": "1:30", "name": "Dance"}, {"time": 200.5, "poster": 205},
                      {"time": "00:05:00", "name": LONG_NAMES[2]}, 400, 500, 600],
         "audio_tracks": [{"lang": "ja", "default": True}, {"source": "media/a_en.ac3", "lang": "en", "stream": 1}],
         "subtitles": [{"file": "media/a.srt", "lang": "ja", "offset": "00:00:01:15"},
                       {"file": "media/b.srt", "lang": "en", "forced": True, "style": {"margin": 30}}],
         "auto_chapter_menu": {"title": "Chapters of the first part", "heading_align": "center",
                               "label_align": "center"},
         "end_action": "title:t2", "prohibit": ["menu", "next"]},
        {"id": "t2", "name": "Clips", "clips": [
            {"source": "media/c1.mp4", "in": 5, "out": "0:20", "transition": "fade"},
            {"source": "media/still.jpg", "duration": 4, "fit": "fill"},
            {"source": "media/c2.mov", "in": "1:00"}],
         "audio": {"codec": "lpcm", "lpcm_bits": 24, "dither": "shibata"}, "end_action": "lastmenu"},
        {"id": "t3", "name": "Slides", "slideshow": {
            "slides": [{"image": "media/s1.jpg", "duration": 3}, {"image": "media/s2.png", "pan_zoom": True},
                       {"image": "media/s3.jpg", "transition": "none"}],
            "audio": ["media/song.mp3"], "transition": "crossfade", "transition_duration": 1.5},
         "aspect": "4:3"},
        {"id": "t4", "source": "media/long.mkv", "in": "0:10", "out": "4:00",
         "chapters": [0, 5, 30, 60, 200, 300], "buttons": [
             {"id": "skip", "start": 20, "end": 40, "x": 500, "y": 300, "width": 120, "height": 60,
              "action": "chapter:t4:3"},
             {"id": "back", "start": 100, "x": 20, "y": 300, "width": 120, "height": 60, "action": "menu:main"}],
         "button_colors": {"highlight": "#FF0000"}},
        {"id": "t5", "source": "media/talk.mp4", "audio": {"codec": "ac3", "channels": 6, "bitrate": "384k"},
         "captions": {"file": "media/talk.scc", "offset": 1.5}, "scan": "pulldown", "remote_menu": "main",
         "auto_chapter_menu": {"labels": False, "selection": "line", "chapters_per_page": 12},
         "chapters": [0, 60, 120, 180, 240, 300, 360, 420, 480, 540, 600]},
    ],
    "menus": [
        {"id": "main", "background": "media/bg.png", "pages": 2, "remember_button": False, "loop_point": 4, "fade_in": 1,
         "texts": [{"text": "Recital", "x": 100, "y": 60, "size": 48,
                    "animate": {"keys": [{"t": 0, "dx": -40, "opacity": 0}, {"t": 2}]}},
                   {"text": "Page two", "x": 100, "y": 60, "page": 2, "animate": {"dy": 20, "fade": True}}],
         "images": [{"file": "media/logo.png", "x": 500, "y": 20, "w": 100, "h": 100,
                     "adjust": {"brightness": 0.1, "crop": {"x": 0.1, "y": 0, "w": 0.8, "h": 1}},
                     "animate": {"scale": 0.5, "duration": 6}}],
         "shapes": [{"x": 0, "y": 400, "w": 720, "h": 80, "color": "#00000080", "rotate": -30}],
         "buttons": [
             {"id": "play", "label": "Play all", "x": 100, "y": 200, "action": "playall",
              "nav": {"down": "parts", "right": "secret"}},
             {"id": "parts", "label": "Parts", "x": 100, "y": 260, "action": "menu:chapters_t1"},
             {"id": "thumb", "label": "First part\nlong label", "x": 300, "y": 200, "action": "chapter:t1:2",
              "override": "menu:main:play",
              "thumbnail": {"x": 300, "y": 120, "w": 160, "h": 90, "mask": "rounded"}},
             {"id": "next", "label": "Next", "x": 600, "y": 420, "action": "page:next", "page": 1},
             {"id": "prev", "label": "Back", "x": 40, "y": 420, "action": "page:prev", "page": 2},
             {"id": "pl", "label": "Playlist", "x": 100, "y": 320, "action": "playlist:best", "page": 2,
              "audio": 2},
             {"id": "secret", "label": "?", "x": 650, "y": 20, "action": "commands:roll", "hidden": True},
             {"id": "drawn", "label": "Drawn", "x": 100, "y": 380, "action": "title:t3",
              "highlight": "drawn", "highlight_area": {"x": 90, "y": 370, "w": 200, "h": 40},
              "transition_effect": "wipeleft"},
             {"id": "res", "label": "Resume", "x": 400, "y": 380, "action": "resume"}]},
        {"id": "extras", "still": True, "remember_button": False, "loop": 2, "end_action": "menu:main", "default_button": "b1",
         "buttons": [{"id": "b1", "label": "Talk", "x": 100, "y": 100, "action": "title:t5"},
                     {"id": "b2", "label": "Audio 2", "x": 100, "y": 160, "action": "audio:2"},
                     {"id": "b3", "label": "Script", "x": 100, "y": 220, "action": "commands:pick"}],
         "button_offset": 10, "return_to": "main", "prohibit": ["title"]},
    ],
    "playlists": [{"id": "best", "items": ["t1:2-3", "t4", "t5:2", "t1:1-7"], "end_action": "menu:extras"}],
    "scripts": {"roll": "$r = random(3); if ($r == 1) play title:t1; else play title:t2;",
                "pick": "if (audio == 1) play chapter:t1:2; else play menu:extras;",
                "unused": "play stop;"},
}

SMALL = {"version": 1, "disc": {"label": "SMALL", "standard": "PAL", "aspect": "4:3"},
         "titles": [{"id": "only", "source": "~/Movies/only.mp4", "auto_chapter_menu": {"id": "cm"},
                     "chapters": [{"time": t, "name": n} for t, n in zip(range(0, 1300, 100), LONG_NAMES)]}]}

BLURAY = {"version": 1, "disc": {"label": "BD", "standard": "NTSC", "aspect": "16:9", "format": "bluray",
                                 "bluray": {"target": "BD50", "quality": 18}},
          "titles": [{"id": f"t{i}", "source": f"media/{i}.mp4", "chapters": list(range(0, 150, 10)),
                      "audio": {"codec": "dts"} if i % 3 == 0 else {}} for i in range(1, 6)]}

# RICH with what a disc cannot have: links to titles that are not there, and
# more registers asked for than the player has
TIGHT = copy.deepcopy(RICH)
TIGHT["playlists"][0]["items"] += ["nope", "t9:1"]
TIGHT["menus"][0]["remember_button"] = TIGHT["menus"][1]["remember_button"] = True
TIGHT["menus"][0]["buttons"][5]["override"] = "menu:main:play"

# RICH with angles (§403, §404): titles with more views, buttons, a title
# button and an end that pick an angle, and one asking for more angles than
# any title has
ANGLED = copy.deepcopy(RICH)
ANGLED["titles"][0]["angles"] = ["media/a2.mp4", "media/a3.mp4"]
ANGLED["titles"][4]["angles"] = ["media/talk2.mp4"]
ANGLED["titles"][3]["buttons"][0]["action"] = "angle:2"
ANGLED["menus"][0]["buttons"][0]["action"] = "angle:2"
ANGLED["menus"][0]["buttons"][1]["action"] = "angle:7"


def _named_values(v, out):
    """Every value in v under each key, to draw mutations from."""
    if isinstance(v, dict):
        for k, x in v.items():
            out.setdefault(k, []).append(x)
            _named_values(x, out)
    elif isinstance(v, list):
        for x in v:
            _named_values(x, out)
    return out


SAFE_VALUES = [None, True, False, 0, 1, 2, 3, -1, 6, 99, 1.5, -0.5, 0.25, 720, 480, 1000, 100000, "", "x",
               "auto", "0:30", "1:02:03.5", "00:00:05:10", "abc", "さくら", "{n}", "{n:>3}", "{p}/{pages}",
               "{x}", "{", "#FFFFFF", "ja", "en", [], {}, "dvd", "bluray", "avchd", "frame", "shape", "drawn",
               "underline", "center", "line", "none", "even", "fit", "manual", "ellipse", "rectangle"]


def _build_mutate(v, rng, pool):
    v = copy.deepcopy(v)
    paths = [p for p in _paths(v) if p]
    p = rng.choice(paths)
    parent = v
    for k in p[:-1]:
        parent = parent[k]
    k = p[-1]
    roll = rng.random()
    if roll < 0.45:
        name = k if isinstance(k, str) else (p[-2] if len(p) > 1 and isinstance(p[-2], str) else "")
        choices = pool.get(name, []) + ACTIONS if name in ("action", "end_action", "first_play", "override",
                                                           "back", "title_key") else pool.get(name, [])
        parent[k] = copy.deepcopy(rng.choice(choices or SAFE_VALUES))
    elif roll < 0.7:
        parent[k] = rng.choice(SAFE_VALUES + ACTIONS)
    elif roll < 0.85 and isinstance(parent, dict):
        del parent[k]
    elif isinstance(parent, list):
        parent.insert(rng.randint(0, len(parent)), copy.deepcopy(rng.choice(parent)))
    else:
        parent[rng.choice(list(pool))] = copy.deepcopy(rng.choice(rng.choice(list(pool.values()))))
    return v


def _facts(rng=None, **kw):
    facts = {"path": "/p/project.oncemore.json", "home": "/home/u", "float_sum": FLOAT_SUM,
             "check_files": False}
    if rng:
        facts["check_files"] = rng.random() < 0.3
        facts["every_file"] = rng.random() < 0.5
        facts["font"] = FONT if rng.random() < 0.4 else None
        facts["slots"] = rng.random() < 0.2
        facts["fmt"] = rng.choice([None, None, None, "dvd", "bluray", "avchd", "web"])
        if rng.random() < 0.2:
            facts["files"] = ["/p/media/a.mp4", "/p/media/bg.png", "/home/u/Movies/only.mp4", "/p/media/s1.jpg"]
            facts["dirs"] = ["/p/media", "/p/extra"]
    facts.update(kw)
    return facts


def _corpus():
    path = os.path.join(ROOT, "tests", "rust_parity_projects.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _marked():
    """Letters with their marks by themselves, as a Mac gives a file's name (DECISIONS §546): every character Unicode
    makes of two or more, alone, in a word and with a mark too many, and kanji that NFC would change."""
    apart = [unicodedata.normalize("NFD", chr(cp)) for cp in range(0xC0, 0x10000) if not 0xD800 <= cp <= 0xDFFF]
    apart = [x for x in apart if len(x) > 1]
    one = [chr(cp) for cp in [*range(0xA0, 0x10000), *range(0x2F800, 0x2FA1E)] if not 0xD800 <= cp <= 0xDFFF and unicodedata.normalize("NFC", chr(cp)) != chr(cp)]
    names = ["タ\u3099ンス発表会_ハ\u309aハ\u309a撮影.mp4", "\ufa1b田 \ufa19戸 か\u3099", "\u3099か", "e\u0323\u0301", "e\u0301\u0323", "q\u0323\u0307", "あ\u3099",
             "\u1112\u1161\u11ab\u1100\u1173\u11af", "\uac00\u11a8", "\u1100", "\u0301", "", "a\u0315\u0300\u05ae\u0300b", "ab" * 9 + "か\u3099"]
    return names + ["|".join(apart[i:i + 200]) for i in range(0, len(apart), 200)] + ["x".join(one[i:i + 200]) for i in range(0, len(one), 200)]


def build_cases(rng):
    from oncemore import schemalite
    schema = _load("oncemore", "project.schema.json")
    out = []
    examples = [{"$file": os.path.join("examples", d, "project.oncemore.json")} for d in ("basic", "batch")]
    for ex in examples:
        for facts in (_facts(), _facts(check_files=True), _facts(check_files=True, every_file=True),
                      _facts(font=FONT), _facts(fmt="bluray"), _facts(slots=True, check_files=True)):
            out.append(C("project.build", ex, facts))
    bases = [RICH, TIGHT, SMALL, BLURAY]
    corpus = _corpus()
    for entry in corpus:
        out.append(C("project.build", entry["data"], dict(entry["facts"], float_sum=FLOAT_SUM)))
    for base in bases:
        for facts in (_facts(), _facts(font=FONT), _facts(check_files=True), _facts(fmt="dvd", font=FONT),
                      _facts(standard_font=None, every_file=True, check_files=True)):
            out.append(C("project.build", base, facts))
    # (§403, §404: angles, and too many of them for each format)
    for n in [1, 8, 9, 254, 255]:
        m = copy.deepcopy(ANGLED)
        m["titles"][0]["angles"] = [f"media/v{i}.mp4" for i in range(n)]
        for fmt in [None, "dvd", "bluray", "avchd", "web"]:
            out.append(C("project.build", m, _facts(fmt=fmt)))
    for fmt in ["{n[0]}", "{n.foo}", "{n!x}", "{n:{n:{n}}}", "{n.real:>{n}}", "{n:,c}", "{n.bit_length}"[:0] + "{n:=}"]:
        m = copy.deepcopy(SMALL)
        m["titles"][0]["auto_chapter_menu"]["label_format"] = fmt
        out.append(C("project.build", m, _facts()))
    # a chapter's name broken before a bracket, and where a person broke it (§447, §448)
    for name in ["36. A-KEY KIDS選抜 『RUN3 BLOCK』", "35. SHIN-YA KIDS選抜 『STAY REAL FLAVA』", "Red\nBlue", "a\r\n b\nc",
                 "04. SHIN-YA KIDS選抜\n『STAY REAL FLAVA STAY REAL FLAVA』", "a (b c", "very long name (with a part of it in brackets) and more", "36. A-KEY\nKIDS選抜 『RUN3 BLOCK』 " * 4]:
        for cm in ({"label_size": 12}, {"chapters_per_page": 8, "label_size": 14, "label_align": "center"},
                   {"chapters_per_page": 12}, {"labels": False}):
            m = copy.deepcopy(SMALL)
            m["titles"][0]["chapters"] = [{"time": "0:00", "name": name}, {"time": "0:30", "name": "x"}]
            m["titles"][0]["auto_chapter_menu"] = cm
            out.append(C("project.build", m, _facts()))
    for page in ["{p[0]}", "{p.foo}", "{pages:,c}", "{p:{pages}}"]:
        m = copy.deepcopy(SMALL)
        m["titles"][0]["auto_chapter_menu"]["page_format"] = page
        out.append(C("project.build", m, _facts()))
    for script in ["$x = 99999999999999999999; play stop;", "$x = 1; play stop;", "if (", "play title:only;"]:
        m = copy.deepcopy(SMALL)
        m["scripts"] = {"s": script}
        m["titles"][0]["end_action"] = "commands:s"
        out.append(C("project.build", m, _facts()))
    pool = {}
    for b in bases + [_load(*ex["$file"].split(os.sep)) for ex in examples] + [e["data"] for e in corpus]:
        _named_values(b, pool)
    sources = bases + [e["data"] for e in corpus[:200]]
    made, invalid = 0, 0
    while made < 2500:
        m = rng.choice(sources)
        for _ in range(rng.choice([1, 1, 2, 3, 5])):
            m = _build_mutate(m, rng, pool)
        if schemalite.validate(m, schema):
            invalid += 1
            if rng.random() > 0.08:
                continue
        made += 1
        out.append(C("project.build", m, _facts(rng)))
    for fmt in ["Chapter {n}", "{n}", "{n:02d}", "{n:>4}", "{n:x}", "{n:#b}", "{n:,}", "{n:_}", "{n:.2f}",
                "{n:e}", "{n:%}", "{n:c}", "{n!r}", "{n!s:>5}", "{n!a}", "{0}", "{}", "{m}", "{n", "n}", "{{n}}",
                "{n:{n}}", "{n:{m}}", "{n:{n}{n}}", "{n:{n:{n}}}", "{n:{{}}}", "{n:>{n}}", "{n.real}", "{n.imag}", "{n.denominator}", "{n:=+6}",
                "{n:*^9}", "{n:z}", "{n:s}", "{n:q}", "{n:,d}", "{n:,x}", "{n:_x}", "{n: }", "{n:-}", "{n:+.3g}",
                "{n:08.3e}", "{n:#o}", "{n:X}", "{n:#X}", "{n:G}", "{n:.0%}", "{n:.1e}", "{n:n}", "第{n}章",
                "{n!x}", "{n!}", "{n:0=5}", "{n:<0}", "{n:,_}", "{n:.}", "{n:.5d}", "{n:#c}"]:
        for n in (1, 7, 12, 99, 255, 1000, 1234567):
            if fmt.count("{") < 2 or n < 1000:     # (not a field a million characters wide)
                out.append(C("project.label_format", fmt, n))
    for fmt in [" ({p}/{pages})", "{p}", "{pages}", "{p:02d} of {pages:>3}", "{q}", "{}", "{0}", "{p",
                "{p!r}", "{p.real}", "{p[0]}", "{p:{pages}}", "{p:z}", "", "{{p}}", "{p:c}", "{p:s}", "{p.x}"]:
        out.append(C("project.page_format_ok", fmt))
    # (§399: label formats as string.Formatter fills them, with its checks)
    for fmt in ["{n:1921}", "{n:1920}", "{n:>01920}", "{n:" + "0" * 5000 + "5}", "{n:" + "0" * 10 + "1921}",
                "{n:٢٠٠٠}", "{n:.1921}", "{n!s:.3000}", "{n!r:>{n}{n}}", "{n:{n:{n:{n}}}}", "{m.x}{n.real}",
                "{n}{n[0]}", "{n.real", "{n[}", "{n!r:q}", "{n!s:=5}", "{n:>{n.real}}", "{n:{n!x}}",
                "{}{n.real}", "{n:{}}", "{n:{0}}", "{n:{m}}{n.real}", "{n:{n}}}", "{n!a:{n}}", "{n:>1234567}",
                "{n:{n:{n}}}{n.real}", "{n:{n:{n.real}}}", "{n:{n:{n:{n.real}}}}", "{١}", "{n!r:,}"]:
        for n in (1, 7, 12, 99, 1000):
            out.append(C("project.label_format", fmt, n))
    plain = copy.deepcopy(SMALL)
    plain["titles"][0]["chapters"] = list(range(0, 1300, 100))
    for fmt in ["{n:9999}", "{n:{n}{n}}", "{n!s:q}", "{n:>{n}}", "Chapter {n:03}", "{n:{n:{n}}}"]:
        for base in (SMALL, plain):
            m = copy.deepcopy(base)
            m["titles"][0]["auto_chapter_menu"]["label_format"] = fmt
            out.append(C("project.build", m, _facts()))
    # (§397: bitrates, playlist chapters and menu sizes too large)
    for where, value in [("disc.video_bitrate", "9" * 400), ("disc.video_bitrate", "abc"),
                         ("disc.web.audio_bitrate", "9" * 400 + "k"), ("audio.bitrate", "9" * 400),
                         ("audio.bitrate", "9" * 309), ("video_bitrate", "9" * 309 + ".5M"),
                         ("video_bitrate", "5.5M"), ("audio.bitrate", "1" * 50)]:
        m = copy.deepcopy(SMALL)
        if where.startswith("disc."):
            node = m["disc"]
            for k in where.split(".")[1:-1]:
                node = node.setdefault(k, {})
        else:
            node = m["titles"][0]
            for k in where.split(".")[:-1]:
                node = node.setdefault(k, {})
        node[where.split(".")[-1]] = value
        for fmt in (None, "web"):
            out.append(C("project.build", m, _facts(fmt=fmt)))
    m = copy.deepcopy(SMALL)
    m["playlists"] = [{"id": "pl", "items": ["only:1234", "only:1-99999", "only:" + "9" * 5000, "only:999",
                                               "only:1-999", "only:0012", "only:12\n", "only:9999-1",
                                               "only:" + "1" * 40 + "-2"]}]
    out.append(C("project.build", m, _facts()))
    for key, value in [("label_size", 1e308), ("heading_size", 1e308), ("nav_size", 1e308),
                       ("margin", 1e308), ("chapters_per_page", 99), ("label_size", 10 ** 6)]:
        m = copy.deepcopy(plain)
        m["titles"][0]["auto_chapter_menu"][key] = value
        out.append(C("project.build", m, _facts()))
    for m in _paged():
        out.append(C("project.build", m, _facts()))
    for text in ODD + LONG_NAMES + ["Recital 2026 さくら", "Ærøskøbing Łódź", "ﬁve ﬂowers", "  a  b  ",
                                    "a" * 40, "ÅÄÖ åäö", "Straße", "İstanbul ılık", "x🎂y", "🎂", "\t\n",
                                    "SAMPLE_DISC", "sample disc", "a\u3000b\u00a0c", "𠮷野家"]:
        out.append(C("project.normalize_label", text))
        out.append(C("project.disc_name", text))
        out.append(C("project.whole", text))
    for text in _marked():
        out.append(C("project.whole", text))
    for tc in ["00:00:01:15", "00:00:01;15", "1:00:00:00", "00:00:00:29", "00:00:00:30", "00:00:00.29",
               "00:00:01:15\n", " 00:00:01:15", "0:0:1:5", "００:００:０１:１５", "00:61:00:00", "x"]:
        for std in ("NTSC", "PAL"):
            out.append(C("subtitles.timecode_seconds", tc, std))
    return out


# -- lpcmfix ----------------------------------------------------------------------------
#
# Program streams made with ffmpeg as oncemore's encoder makes them
# (encode.audio_args, encode.LPCM_FRAME_FILTER, -f dvd with 2048-byte packs),
# at 16 and 24 bits, 48 and 96 kHz, mono, stereo and 5.1, one with a
# picture; 20-bit ones are 24-bit streams whose LPCM headers say 20 bits
# (ffmpeg writes no 20-bit LPCM); then cut short, with bytes changed, with
# packets that hold more than 255 frames, and noise. A case is
# lpcmfix.fix_file on a copy of the input at the output path, `chunk` bytes
# at a time; the test compares the files the two leave.

LPCM_STREAMS = [  # (name, encoder options, rate, channels, filter)
    ("s16_48k_2", ["-c:a", "pcm_s16be"], 48000, 2, "asetnsamples=n=80:p=0"),
    ("s16_96k_2", ["-c:a", "pcm_s16be"], 96000, 2, "asetnsamples=n=160:p=0"),
    ("s16_48k_1", ["-c:a", "pcm_s16be"], 48000, 1, "asetnsamples=n=80:p=0"),
    ("s16_48k_6", ["-c:a", "pcm_s16be"], 48000, 6, "asetnsamples=n=80:p=0"),
    ("s16_48k_2_unframed", ["-c:a", "pcm_s16be"], 48000, 2, None),
    ("s24_48k_2", ["-c:a", "pcm_dvd", "-sample_fmt", "s32"], 48000, 2, None),
    ("s24_96k_2", ["-c:a", "pcm_dvd", "-sample_fmt", "s32"], 96000, 2, None),
    ("s24_48k_1", ["-c:a", "pcm_dvd", "-sample_fmt", "s32"], 48000, 1, None),
    ("s24_48k_6", ["-c:a", "pcm_dvd", "-sample_fmt", "s32"], 48000, 6, None),
]
DVD_MUX = ["-f", "dvd", "-muxrate", "10080000", "-packetsize", "2048"]


def lpcm_stream(ffmpeg, path, codec, rate, channels, framing, seconds, video=False):
    """A DVD program stream of a tone (and a test picture) as oncemore's encoder makes one."""
    import subprocess
    cmd = [ffmpeg, "-nostdin", "-v", "error", "-y"]
    if video:
        cmd += ["-f", "lavfi", "-i", f"testsrc2=size=720x480:rate=30000/1001:duration={seconds}"]
    cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate={rate}:duration={seconds}"]
    if video:
        cmd += ["-c:v", "mpeg2video", "-b:v", "3M", "-g", "15"]
    cmd += codec + ["-ar", str(rate), "-ac", str(channels)]
    if framing:
        cmd += ["-af", framing]
    subprocess.run(cmd + DVD_MUX + [path], check=True, capture_output=True)


def lpcm_headers(data):
    """The offsets of the LPCM headers (substream id byte) in a program stream."""
    out, i = [], 0
    while (i := data.find(b"\x00\x00\x01\xbd", i)) >= 0 and i + 9 <= len(data):
        end = i + 6 + int.from_bytes(data[i + 4:i + 6], "big")
        sub = i + 9 + data[i + 8]
        if data[i + 6] & 0xC0 == 0x80 and sub + 7 <= min(end, len(data)) and 0xA0 <= data[sub] <= 0xA7:
            out.append(sub)
        i = end if end > i else i + 4
    return out


def lpcm_pes(sid, fmt, payload, pts=None):
    """A private stream 1 PES with a DVD LPCM header (and a PTS)."""
    ext = b""
    if pts is not None:
        ext = bytes([0x21 | ((pts >> 29) & 0x0E), (pts >> 22) & 0xFF, ((pts >> 14) & 0xFE) | 1,
                     (pts >> 7) & 0xFF, ((pts << 1) & 0xFE) | 1])
    body = bytes([sid, 7, 0, 4, 0x0C, fmt, 0x80]) + bytes(payload)
    return (b"\x00\x00\x01\xbd" + (3 + len(ext) + len(body)).to_bytes(2, "big")
            + bytes([0x81, 0x80 if ext else 0, len(ext)]) + ext + body)


def lpcmfix_cases(rng, folder, ffmpeg):
    out, inputs = [], []

    def add(name, data):
        path = os.path.join(folder, name)
        with open(path, "wb") as f:
            f.write(data)
        inputs.append(path)
        return path

    def read(path):
        with open(path, "rb") as f:
            return f.read()

    made = {}
    for name, codec, rate, channels, framing in LPCM_STREAMS:
        path = os.path.join(folder, name + ".mpg")
        lpcm_stream(ffmpeg, path, codec, rate, channels, framing, 3)
        inputs.append(path)
        made[name] = read(path)
    video = os.path.join(folder, "s24_48k_2_video.mpg")
    lpcm_stream(ffmpeg, video, LPCM_STREAMS[5][1], 48000, 2, None, 2, video=True)
    inputs.append(video)
    made["video"] = read(video)
    for name in ("s24_48k_2", "s24_96k_2", "s24_48k_6", "video"):
        data = bytearray(made[name])
        for sub in lpcm_headers(data):
            data[sub + 5] = (data[sub + 5] & 0x3F) | 0x40          # 20 bits
        made[name + "_20"] = bytes(data)
        add(name + "_20.mpg", data)
    for name, data in list(made.items()):
        for k in range(3):
            add(f"{name}_cut{k}.mpg", data[:rng.randint(9, len(data) - 1)])
        heads = lpcm_headers(data)
        for k in range(6):
            bad = bytearray(data)
            for _ in range(rng.randint(1, 40)):
                sub = rng.choice(heads)
                at = rng.choice([sub - 9 - bad[sub - 1] + d for d in (4, 5, 6, 7, 8, 9, 10, 13)]
                                + [sub + d for d in range(7)] + [rng.randrange(len(bad))])
                bad[at] = rng.choice([0, 0xFF, 0x80, 0xA0, 0xA8, 0x01, 0xBD, rng.randrange(256)])
            add(f"{name}_bad{k}.mpg", bad)
        # (no PTS on the first packet of the stream: its PTS are left alone)
        nopts = bytearray(data)
        if heads:
            pes = heads[0] - 9 - nopts[heads[0] - 1]
            nopts[pes + 7] &= 0x7F
            add(f"{name}_nopts.mpg", nopts)
    # more than 255 frames in a packet (16-bit mono: 160 bytes a frame), in
    # the first chunk or after a whole one
    for where in (0, 2048 * 512, 2048 * 3 + 100):
        data = bytearray(made["s16_48k_6"][:where]) + lpcm_pes(0xA0, 0x00, 41000, 90000) + b"\0" * 5000
        add(f"many_frames_{where}.mpg", data)
    for fmt in (0x00, 0x01, 0x81, 0x41, 0x97, 0xF7, 0x37):
        data = b"".join(lpcm_pes(0xA0 + rng.randrange(8), fmt, rng.randint(0, 6000),
                                 rng.choice([None, rng.randrange(1 << 33)])) for _ in range(40))
        add(f"made_{fmt:02x}.mpg", data)
    for k in range(6):
        noise = bytearray(rng.randrange(256) for _ in range(rng.randint(0, 30000)))
        for _ in range(rng.randint(0, 60)):
            at = rng.randrange(len(noise) + 1)
            noise[at:at] = b"\x00\x00\x01\xbd" + bytes(rng.randrange(256) for _ in range(rng.randint(0, 20)))
        add(f"noise{k}.mpg", noise)
    add("empty.mpg", b"")
    add("short.mpg", b"\x00\x00\x01\xbd\x00")
    target = os.path.join(folder, "{impl}")
    for i, path in enumerate(inputs):
        chunks = [2048 * 512]
        if i % 3 == 0:
            chunks += [rng.choice([2048, 4096, 2048 * 7, 3000, 100, 1, 0, -1])]
        for chunk in chunks:
            out.append(C("lpcmfix.fix_file", path, f"{target}-{i}-{chunk}.out", chunk))
    for chunk in (2048, -1, 0):
        for name in ("s16_48k_2", "s24_96k_2", "s24_48k_6_20", "video_20"):
            out.append(C("lpcmfix.fix_file", os.path.join(folder, name + ".mpg"),
                         f"{target}-{name}-{chunk}.out", chunk))
    out.append(C("lpcmfix.fix_file", None, os.path.join(folder, "missing", "x.mpg"), 2048))
    out.append(C("lpcmfix.fix_file", None, folder, 2048))
    return out

# -- what reads a built project: author, graph, simulate --------------------------------
#
# The build's own cases (every project of build_cases, with its facts) given
# to a function of the built project; a project with problems gives its
# error, as the build's case does.

def _built(rng, fn, extra=lambda rng, data: []):
    out = []
    for c in build_cases(random.Random("build-393")):
        if c["fn"] == "project.build":
            out.append(C(fn, *c["args"], *extra(rng, c["args"][0])))
    return out


# the disc with more of what the navigation is made of: titlesets, routes
# between them, a playlist across them, title keys of each kind
def _variants():
    out = []
    for tk in [None, "menu:extras", "menu:chapters_t1", "title:t2", "playall", "playlist:best"]:
        for t3 in ["4:3", "16:9"]:
            v = copy.deepcopy(RICH)
            if tk:
                v["disc"]["title_key"] = tk
            v["titles"][2]["aspect"] = t3
            v["titles"][2]["end_action"] = "chapter:t1:3"
            v["titles"][3]["end_action"] = "chapter:t3:2" if t3 == "4:3" else "lastmenu"
            v["titles"][2]["remote_menu"] = "extras"
            out.append(v)
    v = copy.deepcopy(RICH)
    v["disc"]["first_play"] = "playlist:best"
    del v["menus"][1]["loop"]
    v["menus"][0]["buttons_at_loop"] = True
    out.append(v)
    # scripts that read the player and set its registers, behind the first
    # buttons the keys reach
    v = copy.deepcopy(RICH)
    v["scripts"].update({
        "lang": "if (audio_language == 'ja' or s20 == 2) play title:t2; else play menu:extras;",
        "regs": "button = 2048; subtitle = 65; angle = 2; $n += 1; if ($n > 2) play title:t1; else play menu:extras;",
        "odd": "$d = s13; play stop;",
        "count": "$c += 1; $c *= 300; $c *= 300; play stop;",
        "rand": "$r = random(4) + 1; if ($r == 2) play chapter:t1:3; else play playlist:best;"})
    v["menus"][0]["buttons"][0]["action"] = "commands:lang"
    v["menus"][0]["buttons"][1]["action"] = "commands:regs"
    v["menus"][0]["buttons"][2].pop("override")
    v["menus"][0]["buttons"][2].pop("thumbnail")
    v["menus"][0]["buttons"][2]["action"] = "commands:rand"
    v["menus"][1]["buttons"][1]["action"] = "commands:odd"
    v["menus"][1]["buttons"][2]["action"] = "commands:count"
    v["titles"][3]["buttons"][0]["action"] = "commands:rand"
    v["titles"][0]["end_action"] = "commands:regs"
    out.append(v)
    v = copy.deepcopy(SMALL)
    v["disc"]["first_play"] = "playall"
    v["disc"]["subtitles_off"] = True
    out.append(v)
    for tk in [None, "title:t1"]:
        v = copy.deepcopy(ANGLED)
        if tk:
            v["disc"]["title_key"] = tk
        out.append(v)
    return out


def author_cases(rng):
    out = _built(rng, "author.commands")
    for v in _variants():
        for facts in (_facts(), _facts(every_file=True, check_files=True)):
            out.append(C("author.commands", v, facts))
    return out


SIM_KEYS = ["up", "down", "left", "right", "enter", "menu", "title", "next", "prev", "play", "end", "timeout",
            "seek", "return", "angle"]
ODD_KEYS = ["select:1", "select:2", "select:9", "select:x", "select:²", "select:", "seek:5", "seek:-3",
            "seek:1e9", "seek:nan", "seek:inf", "seek:abc", "seek:1_0", "seek: 12.5 ", "seek:", "seek:٣",
            "3", "1", "12", "²", "１", "number:2", "number:11", "number:x", "number:", "number:-1",
            "number:" + "9" * 30, "bogus", "UP", "Enter", ""]
PLAYERS = [None, None, None, {"16": 27233, "0": 25966}, {"20": 2, "16": "27233", "18": 1.5, "13": True}]


def _sim_args(rng, data):
    def items(v, key):
        got = v.get(key) if isinstance(v, dict) else None
        return [x for x in got if isinstance(x, dict)] if isinstance(got, list) else []
    ids = [b.get("id") for k in ("menus", "titles") for x in items(data, k) for b in items(x, "buttons")]
    ids = [i for i in ids if isinstance(i, str)]
    keys = []
    for _ in range(rng.randint(5, 30)):
        roll = rng.random()
        if roll < 0.7:
            keys.append(rng.choice(SIM_KEYS))
        elif roll < 0.85 and ids:
            keys.append("select:" + rng.choice(ids))
        else:
            keys.append(rng.choice(ODD_KEYS))
    return [keys, rng.randint(0, 2 ** 40), rng.choice(PLAYERS)]


def simulate_cases(rng):
    out = _built(rng, "simulate.run", _sim_args)
    for v in _variants():
        for _ in range(60):
            out.append(C("simulate.run", v, _facts(), *_sim_args(rng, v)))
    # (§401: End on a title whose end leads back to itself; select by a
    # number of another script; seek with no place)
    for end in ["title:only", "chapter:only:2", "chapter:only:13", "commands:s", "stop"]:
        m = copy.deepcopy(SMALL)
        m["titles"][0]["end_action"] = end
        m["scripts"] = {"s": "$n += 1; if ($n >= 3) { play stop; } else play title:only;"}
        keys = ["end", "end", "play", "seek:50", "end", "select:٢", "select:²", "seek", "end", "menu", "end"]
        for seed in (1, 2):
            out.append(C("simulate.run", m, _facts(), keys, seed, None))
    return out


def graph_cases(rng):
    out = _built(rng, "graph.build")
    for v in _variants():
        out.append(C("graph.build", v, _facts()))
    return out


JSON_TEXTS = [
    '{"a": [1, 2.5, -0, 1e5, 1E-2, true, false, null], "b": {"c": "d\\n\\u00e9"}}',
    '[NaN, Infinity, -Infinity, 0.5e+3, "\\ud83d\\ude00", "\\/"]',
    '\n\t{ "k" :\r\n "v" , "k2":[ ] ,"k3":{}}  \n',
    '"\\u1234"', '"\\ud83d\\ude00"', '"\u00e9\U0001f600"', '12', '-0.0', '0', '""', '[[[[1]]]]',
    '{"titles": [{"name": "A", "source": "a.mpg", "chapters": [{"time": "0:01:00.5"}]}]}',
]
JSON_BITS = ['"', '\\', 'u', 'd83d', 'dc00', '00e9', ',', ':', '[', ']', '{', '}', ' ', '\n', '\r', '\t',
             '0', '1', '9', '-', '+', '.', 'e', 'E', 'x', 'null', 'tru', 'NaN', 'Inf', '\x01', '\x1f',
             '\ufeff', '\u00e9', '\U0001f600', "'", '/', 'b', 'n']


def _mutate_text(rng, text, bits):
    for _ in range(rng.randint(1, 3)):
        k = rng.randint(0, len(text))
        how = rng.random()
        if how < 0.4:
            text = text[:k] + rng.choice(bits) + text[k:]
        elif how < 0.7:
            text = text[:k] + text[k + rng.randint(1, 3):]
        elif how < 0.85:
            text = text[:k]
        else:
            text = text[:k] + rng.choice(bits) + text[k + 1:]
    return text


def _surrogates(v):
    """Whether a value read holds a lone surrogate (which Rust's str cannot)."""
    if isinstance(v, str):
        return any(0xD800 <= ord(c) < 0xE000 for c in v)
    if isinstance(v, list):
        return any(_surrogates(x) for x in v)
    if isinstance(v, dict):
        return any(_surrogates(k) or _surrogates(x) for k, x in v.items())
    return False


def _readable(text):
    try:
        return not _surrogates(json.loads(text))
    except RecursionError:
        return False
    except ValueError:
        return True


def json_cases(rng):
    """json.loads on texts and broken copies of them: the value, or where and
    why it is refused (Python 3.13's words where they differ)."""
    minor = sys.version_info[1]
    texts = list(JSON_TEXTS) + ['[1, ]', '{"a":1,}', '"\\u12', '"\\ud83d\\ude0', '"\\ud83d\\u', '1.', '1e',
                                '1e+', '-', '\ufeff[]', '', ' ', '9' * 4300, '9' * 4301, '-' + '9' * 4301,
                                '[1, ' + '2' * 5000 + ']', '[1, ' + '2' * 5000 + '.5]', '[1e999, -1e999]']
    for _ in range(2500):
        texts.append(_mutate_text(rng, rng.choice(JSON_TEXTS), JSON_BITS))
    return [C("json.loads", t, minor) for t in texts if _readable(t)]


REQUEST = {"schema": "oncemore/build-request@1", "label": "Spring Concert 2026",
           "titles": [{"name": "Part one", "source": "media/one.mpg",
                       "chapters": [{"time": 0, "name": "Opening"}, {"time": "0:05:00", "name": "Song"},
                                    {"time": 612.5}],
                       "subtitles": [{"file": "media/one.srt", "lang": "en", "default": True}]},
                      {"name": "Part two \u00e9\u66f2", "source": "media/two.mpg",
                       "chapters": [{"time": "0:01:00.250", "name": "Encore"}]},
                      {"name": "Credits", "source": "~/oncemore-parity-missing/credits.mpg"}],
           "menu": {"heading": "Spring Concert", "texts": ["12 May 2026", "Town hall"],
                    "play_label": "WATCH", "chapters_label": "SCENES"}}


def _request_variants(rng):
    one = {"schema": "oncemore/build-request@1", "label": "home video",
           "titles": [{"name": "Summer", "source": "summer.mpg",
                       "chapters": [{"time": "00:00:30", "name": "Beach"}, {"time": 95}]}]}
    out = [REQUEST, one]
    v = copy.deepcopy(one)
    v.update(format="bluray", standard="PAL", aspect="4:3")
    v["titles"][0]["chapters"] = []
    out.append(v)
    v = copy.deepcopy(one)
    v["titles"][0]["chapters"] = [{"time": 0}, {"time": 0.0}, {"time": "0:00:00.000"}]
    v["menu"] = {}
    out.append(v)
    v = copy.deepcopy(REQUEST)
    v["titles"][0]["chapters"] = [{"time": 1e-9}]
    v["titles"][1].pop("chapters")
    v["titles"][1]["subtitles"] = []
    v["menu"] = {"texts": []}
    out.append(v)
    v = copy.deepcopy(one)
    v["titles"][0]["chapters"] = [{"time": 10 ** 400}]
    out.append(v)
    v = copy.deepcopy(one)
    v["titles"][0]["chapters"] = [{"time": float(k * 7)} for k in range(1, 120)]
    out.append(v)
    return out


def _break_request(rng, req):
    r = copy.deepcopy(req)
    how = rng.randint(0, 9)
    t = rng.choice(r["titles"])
    if how == 0:
        r.pop(rng.choice(["schema", "label", "titles"]))
    elif how == 1:
        r[rng.choice(["label", "format", "standard", "aspect", "extra"])] = rng.choice(
            ["", "dvd", "DVD", 5, None, "PAL", "4:3", "16:10", [], "x" * 40])
    elif how == 2:
        t[rng.choice(["name", "source", "chapters", "subtitles", "other"])] = rng.choice(
            ["", "a.mpg", 3, [], [{}], None, "x" * 70])
    elif how == 3:
        t["chapters"] = [{"time": rng.choice(["1:60:00", "0:00:00.1234", "100:00:00", "0:0:1", -1, "5",
                                              True, None, 12.5, "09:59:59.999"])}]
    elif how == 4:
        t["subtitles"] = [{"file": rng.choice(["", "s.srt", 4]), "lang": rng.choice(["en", "EN", "eng", 1]),
                           "default": rng.choice([True, "yes"])}]
    elif how == 5:
        r["menu"] = rng.choice([{"heading": ""}, {"texts": ["a", "b", "c", "d"]}, {"play_label": "x" * 31},
                                {"other": 1}, [], {"texts": [""]}, {"chapters_label": "C"}])
    elif how == 6:
        r["titles"] = r["titles"] * rng.randint(2, 3)
    elif how == 7:
        r["titles"] = []
    elif how == 8:
        r["schema"] = rng.choice(["oncemore/build-request@2", 1])
    else:
        r = rng.choice([[], "text", 1, None, {"schema": "oncemore/build-request@1"}])
    return r


def request_cases(rng, folder=None):
    """A build request file in a folder of its own (with its video and
    subtitle files there or not, all with one modification time): read as
    read_request reads it, its project, token and chapters, and confirmed()
    with no token, a wrong one and its own; the project is built with the
    case's facts. Broken files: schema problems, JSON broken in its text,
    CRLF line ends, a second BOM, and no file at all."""
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-request")
    minor = sys.version_info[1]
    givens = [None, "", "{token}", "0123456789abcdef"]
    out = []
    variants = _request_variants(rng)
    for k in range(400):
        req = rng.choice(variants)
        if k % 3 == 1:
            req = _break_request(rng, req)
        text = json.dumps(req, indent=rng.choice([None, 2]), ensure_ascii=rng.random() < 0.5)
        if k % 5 == 2:
            text = _mutate_text(rng, text, JSON_BITS)
            if not _readable(text):
                continue
        if k % 7 == 3:
            text = text.replace("\n", "\r\n")
        if k % 11 == 4:
            text = rng.choice(["\ufeff", "\ufeff\ufeff", ""]) + text
        files = {"request.json": text if k % 37 != 5 else None}
        for name in ("media/one.mpg", "media/two.mpg", "media/one.srt", "summer.mpg"):
            files[name] = rng.choice([None, "", "video " * rng.randint(1, 50)])
        facts = {"every_file": rng.random() < 0.7, "home": "/home/u"}
        out.append(C("request.request", os.path.join(folder, f"case{k}"), files, "request.json", facts,
                     givens, minor))
    # (§397: integers of more digits than Python reads; §401: a folder in
    # the request's place, a request that is not UTF-8)
    base = json.dumps(variants[0])
    long = "1" + "0" * 4400
    texts = [base.replace('{"time": 0,', '{"time": ' + long + ',', 1),
             base.replace('{"time": 0,', '{"time": -' + long + ',', 1),
             base[:-1] + ', "x": [1, {"y": ' + long + '}], "z": ' + "9" * 4301 + "}",
             base[:-1] + ', "x": ' + long + ', "x": 2}',
             base[:-1] + ', "x": ' + "9" * 4300 + "}",
             base[:-1] + ', "x": ' + long + ".5}",
             "[" + long + ", 1]", long, "[" + long + ", ]",
             {"hex": base.encode("utf-8").hex() + "ff"}, {"hex": "efbbbf" + base.encode("cp932", "replace").hex()},
             {"hex": "feff" + base.encode("utf-16-be").hex()}, {"folder": True}]
    for k, text in enumerate(texts):
        files = {"request.json": text, "media/one.mpg": "video", "media/two.mpg": "video"}
        out.append(C("request.request", os.path.join(folder, f"long{k}"), files, "request.json",
                     {"every_file": True, "home": "/home/u"}, givens, minor))
    return out


def _es(rng, interlaced=False, pictures=None):
    """An MPEG-2 video elementary stream's headers, with random bytes for
    the slices (no start code in them): sequence header and extension,
    GOPs, pictures in coded order with their temporal references, picture
    coding extensions."""
    def junk(n):
        return bytes(rng.choice([rng.randint(1, 255), 0]) if k % 3 else rng.randint(1, 255) for k in range(n))
    out = bytearray()
    seq_ext = bytes([0x14 | rng.randint(0, 3), 0x8A if not interlaced else 0x82, 0, 0x01, 0, 0])
    for g in range(rng.randint(1, 4)):
        out += b"\x00\x00\x01\xb3" + bytes([0x2d, 0x01, 0xe0, rng.choice([0x31, 0x34, 0x24]), 0xff, 0xff, 0xe0, 0x18])
        out += b"\x00\x00\x01\xb5" + seq_ext
        out += b"\x00\x00\x01\xb8" + junk(4)
        n = pictures or rng.randint(1, 12)
        order = list(range(n))
        if rng.random() < 0.6:
            rng.shuffle(order)
        for tr in order:
            if rng.random() < 0.05:
                tr = rng.randint(0, 1023)
            out += b"\x00\x00\x01\x00" + bytes([tr >> 2, ((tr & 3) << 6) | rng.randint(0, 63)]) + junk(2)
            out += b"\x00\x00\x01\xb5" + bytes([0x8f, 0xff, rng.randint(0, 255), rng.randint(0, 255), 0x80])
            out += b"\x00\x00\x01\x01" + junk(rng.randint(0, 40))
        if rng.random() < 0.2:
            out += b"\x00\x00\x01\xb5" + bytes([0x2f]) + junk(5)
    return bytes(out)


def _ps(rng, es, broken=False):
    """A program stream carrying `es` in video packets cut anywhere, with
    pack headers, audio and padding packets between."""
    out, o = bytearray(), 0
    while o < len(es):
        out += b"\x00\x00\x01\xba" + bytes([0x44, 0, 4, 0, 4, 1, 1, 0x89, 0xc3]) + bytes([0xf8 | (s := rng.randint(0, 3))])
        out += b"\xff" * s
        for _ in range(rng.randint(0, 2)):
            kind = rng.choice([0xc0, 0xbd, 0xbe])
            body = bytes(rng.randint(1, 255) for _ in range(rng.randint(0, 20)))
            out += b"\x00\x00\x01" + bytes([kind]) + len(body).to_bytes(2, "big") + body
        n = rng.randint(1, 60)
        hdr = rng.choice([0, 0, 5, 3])
        payload = es[o:o + n]
        o += n
        body = bytes([0x81, 0x80, hdr]) + b"\x21" * hdr + payload
        out += b"\x00\x00\x01" + bytes([rng.choice([0xe0, 0xe0, 0xe1])]) + len(body).to_bytes(2, "big") + body
    if rng.random() < 0.5:
        out += b"\x00\x00\x01\xb9"
    if broken:
        how = rng.randint(0, 3)
        k = rng.randint(0, len(out))
        if how == 0:
            out[k:k] = b"\x12\x34"
        elif how == 1:
            del out[k:]
        elif how == 2:
            out[k:k] = b"\x00\x00\x01\xe0\x00\x02\x81"
        else:
            out[k:k] = b"\x00\x00\x01\xe0\x00\x05\x81\x80\x40\x00\x00"
    return bytes(out)


def pulldown_cases(rng, folder=None, ffmpeg=None):
    """soft_pulldown on elementary streams (with B-frame orders, odd
    temporal references, cut short); patch_file and
    progressive_program_stream on files: program streams cut anywhere,
    interlaced ones (left alone), broken ones (refused halfway), empty and
    tiny files, and, with ffmpeg, streams as oncemore's encoder makes them."""
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-pulldown")
    os.makedirs(folder, exist_ok=True)
    out = []
    for k in range(600):
        es = _es(rng, interlaced=rng.random() < 0.1)
        if k % 4 == 1:
            es = es[:rng.randint(0, len(es))]
        out.append(C("pulldown.soft_pulldown", es.hex()))
    for x in ["", "000001", "000001b3", "000001b5" + "18" * 5, "00000100" + "ff" * 5, "0000010000000001b58f"]:
        out.append(C("pulldown.soft_pulldown", x))
    files = []

    def add(name, data):
        path = os.path.join(folder, name)
        with open(path, "wb") as f:
            f.write(data)
        files.append(path)

    for k in range(150):
        es = _es(rng, interlaced=k % 10 == 3)
        add(f"es{k}.m2v", es)
        add(f"ps{k}.mpg", _ps(rng, es, broken=k % 5 == 2))
    for name, data in (("empty", b""), ("tiny", b"\x00\x00\x01"), ("pack", b"\x00\x00\x01\xba\x44"),
                       ("noise", bytes(rng.randint(0, 255) for _ in range(3000)))):
        add(name + ".bin", data)
    if ffmpeg:
        import subprocess
        for name, opts in (("film.m2v", ["-r", "24000/1001", "-f", "mpeg2video"]),
                           ("p25.mpg", ["-r", "25"] + DVD_MUX), ("p30.mpg", ["-r", "30000/1001"] + DVD_MUX),
                           ("i30.mpg", ["-r", "30000/1001", "-flags", "+ilme+ildct"] + DVD_MUX)):
            path = os.path.join(folder, name)
            subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i",
                            "testsrc2=size=720x480:duration=4", "-c:v", "mpeg2video", "-bf", "2", "-g", "12"]
                           + opts + [path], check=True, capture_output=True)
            files.append(path)
    for k, path in enumerate(files):
        for fn in ("pulldown.patch_file", "pulldown.progressive"):
            out.append(C(fn, path, os.path.join(folder, f"{{impl}}-{k}-{fn[9:]}.out")))
    return out


NAMES = ["Part one", "", "Straße", "\u212a\u00e9lvin", "\u7b2c\u4e00\u90e8 \u767a\u8868\u4f1a", "x" * 40,
         "  spaced  out  ", "\u0130stanbul", "\uff21\uff22\uff23 wide", "a_b-c.d", "\u03c3\u03a3",
         "\u30b7\u30fc\u30f3" * 9, "ﬁne", "Ünïcödé ŉ", "123", "!!!", "\u00a0nbsp\u3000ideo\u3000"]


def _menu_project(rng):
    titles = []
    for k in range(rng.choice([0, 1, 1, 2, 3, 6, 8])):
        t = {"id": rng.choice([f"t{k + 1}", f"title_{k}", f"\u984c{k}"])}
        if rng.random() < 0.8:
            t["name"] = rng.choice(NAMES)
        if rng.random() < 0.5:
            t["auto_chapter_menu"] = rng.choice([True, {}, {"id": "scenes"}, {"id": None}, {"id": f"c{k}"}, 1,
                                                 "yes", {"title": "x"}])
        if rng.random() < 0.4:
            t["audio_tracks"] = [{}] * rng.randint(0, 8)
        if rng.random() < 0.4:
            t["subtitles"] = [{}] * rng.randint(0, 32)
        titles.append(t)
    disc = {"standard": rng.choice(["NTSC", "PAL"]), "aspect": rng.choice(["16:9", "4:3", None])}
    if rng.random() < 0.8:
        disc["label"] = rng.choice(["MY_WEDDING_2026", "SPRING_CONCERT", "A", "", "VERY_LONG_LABEL_" * 3,
                                    "\u7d50\u5a5a\u5f0f_\u62ab\u9732\u5bb4", "\u767a\u8868\u4f1a" * 10])
    data = {"disc": disc}
    if titles or rng.random() < 0.5:
        data["titles"] = titles
    if rng.random() < 0.4:
        data["playlists"] = [{"id": f"pl{k}", **({"name": rng.choice(NAMES)} if rng.random() < 0.7 else {})}
                             for k in range(rng.randint(0, 5))]
    return data


def templates_cases(rng):
    """make_menu with every template on made-up projects: no titles to
    eight, Japanese and other letters in the names and the label (cut to
    fit, ids from the action), chapter menus given every way, playlists,
    streams, NTSC and PAL, 4:3; and refused templates and standards."""
    out = []
    for k in range(2000):
        data = _menu_project(rng)
        tpl = rng.choice(["classic", "banner", "minimal", "setup"])
        out.append(C("templates.make_menu", tpl, data, rng.choice(["main", "m2"]),
                     rng.choice([None, None, "menu:main", ""]), FLOAT_SUM))
    for tpl, data in (("fancy", {"disc": {"standard": "NTSC"}}), ("classic", {"disc": {"standard": "SECAM"}}),
                      ("classic", {}), ("setup", {"disc": {}}), ("banner", {"disc": {"standard": "PAL"}})):
        out.append(C("templates.make_menu", tpl, data, "main", None, FLOAT_SUM))
    for _ in range(40):
        data = _menu_project(rng)
        how = rng.randint(0, 3)
        tpl = rng.choice(["classic", "banner", "minimal", "setup"])
        if how == 0:
            data.pop("disc")
        elif how == 1:
            data["disc"]["standard"] = rng.choice(["SECAM", "ntsc", "", "NTSC-J"])
        elif how == 2:
            tpl = rng.choice(["Classic", "", "grid", "setup "])
        else:
            data["titles"] = [{"name": "Untitled"}]
        out.append(C("templates.make_menu", tpl, data, "main", None, FLOAT_SUM))
    return out


ENCODE_VALUES = {
    "video_bitrate": ["5M", "8M", "1M", "999k", "9M", 6000000, 5.5e6, "6.5M", "fast", True, None, 1e309, -1, "8000k",
                      "8000001", 8000000.5, "1.0M"],
    "scan": ["progressive", "interlaced", "tff", "bff", "auto", 1, None],
    "fit": ["fit", "fill", "stretch", "crop", "pad", "", None],
    "tone_map": [True, False, "auto", "hable", None, 0],
    "codec": ["ac3", "lpcm", "mp2", "dts", "aac", 3, None],
    "bitrate": ["192k", "256k", "448k", "640k", "1M", 192000, "x", None],
    "channels": [1, 2, 6, 8, 0, "2", 2.0, None],
    "passthrough": [True, False, "yes", None],
    "lpcm_bits": [16, 20, 24, 32, "24", None],
    "dither": [True, False, "triangular", None],
    "loudness": [-23, -16, -70, 0, 5, "-23", -23.5, None],
}


def encodepresets_cases(rng):
    """settings_of on titles, check on settings: every key with good and
    wrong values, keys that are no encode setting, settings and audio of
    the wrong type, bit rates outside 1M to 8M."""
    out = []
    picture = ["video_bitrate", "scan", "fit", "tone_map"]
    sound = ["codec", "bitrate", "channels", "passthrough", "lpcm_bits", "dither", "loudness"]
    for _ in range(1500):
        s = {k: rng.choice(ENCODE_VALUES[k]) for k in rng.sample(picture, rng.randint(0, 4))}
        if rng.random() < 0.7:
            s["audio"] = {k: rng.choice(ENCODE_VALUES[k]) for k in rng.sample(sound, rng.randint(0, 5))}
        if rng.random() < 0.15:
            rng.choice([s, s.get("audio", s)])[rng.choice(["language", "delay", "gain", "name", "x"])] = 1
        if rng.random() < 0.03:
            s["audio"] = rng.choice([None, [], "ac3", 1])
        title = dict(s, id="t1", name="Part", source="a.mp4")
        out.append(C("encodepresets.settings_of", title))
        out.append(C("encodepresets.check", {k: v for k, v in s.items() if v is not None}
                     if rng.random() < 0.6 else s))
    for x in ([], "x", None, 1, {}, {"audio": {}}):
        out.append(C("encodepresets.check", x))
        out.append(C("encodepresets.settings_of", x))
    out.append(C("encodepresets.document", "Mine", {"scan": "progressive"}))
    out.append(C("encodepresets.document", "\u79c1\u306e", {}))
    return out


def _enc_settings(rng):
    picture = ["video_bitrate", "scan", "fit", "tone_map"]
    sound = ["codec", "bitrate", "channels", "passthrough", "lpcm_bits", "dither", "loudness"]
    if rng.random() < 0.5:
        return rng.choice([{}, {"video_bitrate": "6M", "scan": "progressive"}, {"fit": "fill"},
                           {"video_bitrate": 5000000, "audio": {"codec": "ac3", "bitrate": "448k"}},
                           {"tone_map": True, "audio": {"channels": 2}}])
    s = {k: rng.choice([v for v in ENCODE_VALUES[k] if v != 1e309]) for k in rng.sample(picture, rng.randint(0, 3))}
    if rng.random() < 0.6:
        s["audio"] = {k: rng.choice(ENCODE_VALUES[k]) for k in rng.sample(sound, rng.randint(0, 3))}
    if rng.random() < 0.1:
        s["x"] = 1
    if rng.random() < 0.4:
        s = {k: v for k, v in s.items() if v is not None}
    return s


PRESET_NAMES = ["My preset", "  私の設定  ", "", None, "Ünïcode Straße", "a" * 100, "İstanbul", "---", 5, 0, True,
                [1], {"x": 1}, 2.5, "x/y", "\t", "Preset 2", "ǅ"]
PRESET_IDS = ["my_preset", "preset", "abc\n", "Bad", "", "-x", "a" * 64, "a" * 65, "x.y", "my_preset_2", "../x",
              "menu", "q"]


def presetlib_cases(rng, folder=None):
    """The encode-preset library's files (step 4, §402): a folder with
    presets in it (good ones, damaged JSON, a BOM, CRLF, not UTF-8, not an
    object, bad settings, names that are no id, a folder named .json),
    then list, save (names slugged, ids counted up), get, import and
    delete in turn; each result or error and the files left. And where
    the library is, from the environment."""
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-presetlib")
    minor = sys.version_info[1]
    out = []
    for k in range(260):
        files = {}
        for _ in range(rng.randint(0, 5)):
            pid = rng.choice(PRESET_IDS[:3] + PRESET_IDS[5:] + ["zz", "b-1", "UPPER", "with space"])
            doc = {"oncemore_encode_preset": rng.choice([1, 1, 1, 2, "1", True, 1.0]),
                   "name": rng.choice(PRESET_NAMES), "settings": _enc_settings(rng)}
            if rng.random() < 0.1:
                doc = rng.choice([[], "x", 3, None, {"settings": []}, {"settings": 0}, {"name": "n"}])
            text = json.dumps(doc, indent=rng.choice([None, 2]), ensure_ascii=rng.random() < 0.5)
            r = rng.random()
            if r < 0.08:
                text = _mutate_text(rng, text, JSON_BITS)
            elif r < 0.12:
                text = text.replace("\n", "\r\n").replace(",", ",\r")
            raw = text.encode("utf-8", "surrogatepass")
            if rng.random() < 0.05:
                raw = rng.choice([b"\xef\xbb\xbf", b"\xff", b"{\x80}"]) + raw
            files[pid + rng.choice([".json"] * 6 + [".txt", ""])] = raw.hex()
        if rng.random() < 0.05:
            files["dir.json"] = None
        ops = []
        for _ in range(rng.randint(1, 6)):
            r = rng.random()
            if r < 0.2:
                ops.append(["list"])
            elif r < 0.45:
                ops.append(["save", _enc_settings(rng), rng.choice(PRESET_NAMES)])
            elif r < 0.65:
                ops.append(["get", rng.choice(PRESET_IDS + [p.rsplit(".", 1)[0] for p in files] * 4)])
            elif r < 0.85:
                doc = {"oncemore_encode_preset": rng.choice([1, 1, 2, True, 1.0, "1", None]),
                       "name": rng.choice(PRESET_NAMES), "settings": _enc_settings(rng)}
                text = json.dumps(doc) if rng.random() < 0.85 else rng.choice(["", "{", "[]", "1", "null", "{}"])
                ops.append(["import", text])
            else:
                ops.append(["delete", rng.choice(PRESET_IDS + [p.rsplit(".", 1)[0] for p in files])])
        ops.append(["list"])
        out.append(C("encodepresets.library", os.path.join(folder, "{impl}", f"lib{k}"), files, ops, minor))
    for env in [{"ONCEMORE_ENCODE_PRESETS": "/p/q"}, {"ONCEMORE_ENCODE_PRESETS": "", "ONCEMORE_TEMPLATES": "/t/x"},
                {"ONCEMORE_ENCODE_PRESETS": None, "ONCEMORE_TEMPLATES": None, "XDG_DATA_HOME": "/d",
                 "HOME": "/home/u"},
                {"ONCEMORE_ENCODE_PRESETS": None, "ONCEMORE_TEMPLATES": None, "XDG_DATA_HOME": "", "HOME": "/home/u"},
                {"ONCEMORE_ENCODE_PRESETS": None, "ONCEMORE_TEMPLATES": "/t/", "HOME": "/"},
                {"ONCEMORE_ENCODE_PRESETS": None, "ONCEMORE_TEMPLATES": None, "XDG_DATA_HOME": None, "HOME": "/"},
                {"ONCEMORE_ENCODE_PRESETS": None, "ONCEMORE_TEMPLATES": "rel/t", "HOME": "/h"}]:
        out.append(C("encodepresets.library_path", env))
    return out


def projectfile_cases(rng, folder=None):
    """load_project's file reading (step 4, §402): a project file (the
    examples and the test projects) written as people and tools leave it,
    whole, with its JSON broken, CRLF or CR line ends, a BOM, bytes that
    are not UTF-8, an int of 5000 digits; given as the file, its folder,
    or a path that is not there; then built with the case's facts."""
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-projectfile")
    minor = sys.version_info[1]
    datas = [_load("examples", d, "project.oncemore.json") for d in ("basic", "batch")] + [RICH, TIGHT, SMALL, BLURAY]
    out = []
    for k in range(240):
        data = copy.deepcopy(rng.choice(datas))
        text = json.dumps(data, indent=rng.choice([None, 2, 4]), ensure_ascii=rng.random() < 0.5)
        r = rng.random()
        if r < 0.25:
            text = _mutate_text(rng, text, JSON_BITS)
        elif r < 0.3:
            text = text.replace("{", '{"big": ' + "7" * 5000 + ", ", 1)
        if rng.random() < 0.15:
            text = text.replace("\n", rng.choice(["\r\n", "\r"]))
        raw = text.encode("utf-8", "surrogatepass")
        r = rng.random()
        if r < 0.05:
            raw = b"\xef\xbb\xbf" + raw
        elif r < 0.08:
            i = rng.randrange(len(raw) + 1)
            raw = raw[:i] + rng.choice([b"\xff", b"\xe3\x81", b"\xc0\xaf"]) + raw[i:]
        case = os.path.join(folder, f"case{k}")
        os.makedirs(case, exist_ok=True)
        name = rng.choice(["project.oncemore.json"] * 3 + ["mine.json"])
        with open(os.path.join(case, name), "wb") as f:
            f.write(raw)
        path = rng.choice([os.path.join(case, name)] * 4 + [case, case + "/", os.path.join(case, "gone.json")])
        out.append(C("project.load", path, _facts(every_file=rng.random() < 0.7, check_files=rng.random() < 0.5),
                     minor))
    os.makedirs(os.path.join(folder, "nested", "project.oncemore.json"), exist_ok=True)
    out.append(C("project.load", os.path.join(folder, "nested"), _facts(), minor))
    for p in ["", ".", "examples/basic", "examples/basic/", "./examples//basic/../basic", "/", "a/b/../../c",
              "examples/basic/project.oncemore.json", "//x//y/"]:
        out.append(C("project.resolve_path", p))
    return out


def presets_cases(rng, folder=None):
    """The presets listed (in each language and none), each one's project,
    unknown ones, and new projects from them: labels, standards and
    aspects given, refused, and a folder that already has a project."""
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-presets")
    ids = ["recital-dvd", "wedding-bluray", "concert-hifi-bluray", "concert-hifi-dvd", "home-movies"]
    out = [C("presets.list", lang) for lang in (None, "en", "ja", "fr", "")]
    out += [C("presets.project", pid) for pid in ids + ["", "Recital-DVD", "nope", "home-movies "]]
    for k in range(300):
        out.append(C("presets.new", os.path.join(folder, f"{{impl}}-{k}"), rng.choice(ids + ["missing"]),
                     rng.choice([None, "", "  ", " Our day ", "\u7d50\u5a5a\u5f0f", 5, "x" * 50]),
                     rng.choice([None, "NTSC", "PAL", "SECAM", "ntsc", 1]),
                     rng.choice([None, "16:9", "4:3", "21:9"]), rng.random() < 0.3,
                     rng.choice([None, None, None, "{}", ""])))
    return out


CHAPTER_NAMES = ["Opening", "Act 2", "", "  ", "\u7b2c\u4e00\u5e55", "Q&A <live>", "a\tb", "x" * 90, "#hash",
                 "=eq", "Name=Value", "\u00a0nbsp\u00a0", "Straße"]
CHAPTER_TIMES = ["00:00:00.000", "0:00", "0", "00:12:30.000", "12:30", "75", "1:02:03.5", "1:02:03,250",
                 "00:00:01.0005", "1:2:3", "00:10:00.123456789", "99:59:59.999", "3600", "0.0004",
                 "00:00:00.0015", "5:00", "0:05:00.000", "00:45:10.010", "2:00:00"]
BAD_TIMES = ["0:60:00", "-1", "abc", "", "\u0661\u0662", "1e3", "1:2:3:4"]
FPS = [[30000, 1001], [25, 1], [24000, 1001], [60000, 1001], [50, 1], [24, 1]]


def _chapter_text(rng):
    lines = []
    form = rng.choice(["text", "ogm", "ogm-lower", "mixed"])
    for k in range(rng.randint(0, 12)):
        t = rng.choice(CHAPTER_TIMES if rng.random() < 0.97 else BAD_TIMES)
        n = rng.choice(CHAPTER_NAMES)
        if form == "text" or (form == "mixed" and rng.random() < 0.5):
            lines.append(rng.choice([f"{t} {n}", f"{t}\t{n}", t, f"  {t}   {n}  ", f"# {t}", ""]))
        else:
            num = rng.choice([f"{k + 1:02d}", str(k + 1), f"{k + 1:03d}", "\u0661", "7"])
            word = "chapter" if form == "ogm-lower" else rng.choice(["CHAPTER", "Chapter", "CHAPTER"])
            if rng.random() < 0.95:
                lines.append(f"{word}{num}{rng.choice(['=', ' = ', '='])}{t}")
            if rng.random() < 0.8:
                lines.append(f"{word}{num}{rng.choice(['NAME', 'name', 'NAME '])}={n}")
    if rng.random() < 0.05:
        lines.insert(rng.randint(0, len(lines)), rng.choice(["garbage", "CHAPTERx=1", "\u2028", "\x0c"]))
    end = rng.choice(["\n", "\r\n", "\r", "\u2028", "\x1e"])
    text = end.join(lines) + rng.choice(["", end])
    if rng.random() < 0.1:
        text = rng.choice(["\ufeff", " \n", "\t"]) + text
    return text


def chapterfile_cases(rng):
    """Chapter files in the text and OGM forms (and broken ones), read,
    written in each form and kept on frames; clock and keep_frame at
    every frame rate; bytes as UTF-8, UTF-8 with a BOM and UTF-16."""
    out = []
    for _ in range(1500):
        text = _chapter_text(rng)
        out.append(C("chapterfile.read", text, rng.choice([None] * 8 + ["text", "ogm", "srt", ""]), rng.choice(FPS)))
    for _ in range(600):
        t = rng.choice([rng.uniform(0, 7200), rng.randint(0, 7200) / 1000, rng.randint(0, 100) / 29.97,
                        rng.randint(0, 100000) * 1001 / 30000, 0.0, -1.5, 1e-9, 0.0005, 0.0015, 2.5e-3])
        out.append(C("chapterfile.keep_frame", t, rng.choice(FPS)))
        out.append(C("chapterfile.clock", t, rng.choice([0, 1, 3, 6, 9])))
    for text in ["CHAPTER01=00:00:00.000", "Chapter list", "\u7b2c1\u7ae0 00:01", "<x>"]:
        for enc in ("utf-8", "utf-8-sig", "utf-16", "utf-16-be", "utf-16-le"):
            raw = text.encode(enc)
            if enc == "utf-16-be":
                raw = b"\xfe\xff" + raw
            elif enc == "utf-16-le":
                raw = b"\xff\xfe" + raw
            out.append(C("chapterfile.decode", raw.hex()))
    # step 4 (§402): Matroska chapter XML, Shift_JIS bytes, broken UTF-16
    for k in range(700):
        text = _chapter_xml(rng)
        if k % 3 == 1:
            for _ in range(rng.randint(1, 2)):
                i = rng.randrange(len(text) + 1)
                text = text[:i] + rng.choice(XML_BITS + ["<!DOCTYPE x>", "<!entity", "<!EntIty", "</ChapterAtom>",
                                                         "<ChapterAtom/>"]) + text[i:]
        out.append(C("chapterfile.read", text, rng.choice([None] * 6 + ["xml", "text"]), rng.choice(FPS)))
    for _ in range(200):
        text = _chapter_text(rng) if rng.random() < 0.5 else _chapter_xml(rng)
        try:
            raw = text.encode("cp932")
        except UnicodeEncodeError:
            raw = text.encode("utf-8")
        r = rng.random()
        if r < 0.3:
            raw = rng.choice([b"\x82\xa0\x81", b"\x80", b"\xff", b"\xa0", b"\xfd", b"\x81\x7f"]) + raw
        elif r < 0.5:
            raw = rng.choice([b"\xff\xfe", b"\xfe\xff"]) + raw[:rng.randrange(len(raw) + 1)]
        elif r < 0.6:
            raw = b"\xff\xfe" + text.encode("utf-16-le") + rng.choice([b"\x00", b"\x00\xd8", b"\x00\xdc\x41\x00", b""])
        out.append(C("chapterfile.decode", raw.hex()))
    # (broken UTF-16: an odd byte at the end, lone surrogates; §405)
    for raw in [b"\xff\xfea\x00b", b"\xff\xfe\x00\xd8a\x00", b"\xfe\xff\xdc\x00\x00a", b"\xff\xfe",
                b"\xfe\xff\x00", b"\xff\xfe\x3d\xd8\x02\xde", b"\xff\xfe\x3d\xd8", b"\xfe\xff\xd8\x3d\xd8\x3d",
                b"\xff\xfe\xff\xfea\x00"]:
        out.append(C("chapterfile.decode", raw.hex()))
    return out


CHAPTER_XML_NAMES = ["Opening", "第一部 発表会", "A &amp; B", "", "  spaced  ", "&lt;x&gt;"]


def _chapter_xml(rng):
    """Matroska chapter XML: editions (a default one or not), atoms hidden,
    disabled or without a start, names or none, namespaces, comments."""
    editions = []
    for _ in range(rng.choice([0, 1, 1, 1, 2, 3])):
        atoms = []
        for _ in range(rng.randint(0, 6)):
            parts = []
            if rng.random() < 0.93:
                t = rng.choice(CHAPTER_TIMES if rng.random() < 0.95 else BAD_TIMES)
                parts.append(f"<ChapterTimeStart>{rng.choice(['', ' '])}{t}</ChapterTimeStart>")
            if rng.random() < 0.15:
                parts.append(f"<ChapterFlagHidden>{rng.choice(['1', '0', ' 1 '])}</ChapterFlagHidden>")
            if rng.random() < 0.15:
                parts.append(f"<ChapterFlagEnabled>{rng.choice(['1', '0'])}</ChapterFlagEnabled>")
            if rng.random() < 0.8:
                name = rng.choice(CHAPTER_XML_NAMES)
                parts.append(rng.choice([f"<ChapterDisplay><ChapterString>{name}</ChapterString>"
                                         "<ChapterLanguage>jpn</ChapterLanguage></ChapterDisplay>",
                                         "<ChapterDisplay/>", f"<ChapterString>{name}</ChapterString>"]))
            rng.shuffle(parts)
            atoms.append("<ChapterAtom>" + rng.choice(["", "\n  "]).join(parts) + "</ChapterAtom>")
        flag = rng.choice(["", "<EditionFlagDefault>1</EditionFlagDefault>", "<EditionFlagDefault>0</EditionFlagDefault>",
                           "<EditionFlagDefault> 1</EditionFlagDefault>"])
        editions.append(f"<EditionEntry>{flag}{''.join(atoms)}</EditionEntry>")
    ns = rng.choice(["", ' xmlns="urn:matroska"', ' xmlns:m="urn:m"'])
    head = rng.choice(['<?xml version="1.0" encoding="UTF-8"?>\n', "", "\ufeff", "  \n", "<!-- chapters -->"])
    body = f"<Chapters{ns}>" + "\n".join(editions) + "</Chapters>"
    if rng.random() < 0.1:
        body = f"<Tags><x>{body}</x></Tags>"
    return head + body + rng.choice(["", "\n", "\r\n"])


def _vts_ifo(rng, titles):
    """A titleset IFO's bytes: its part-of-title table (sector 1) and its
    program chains (sector 2 on), each title one PGC with its chapters'
    programs and cells; `titles`: the first sectors of each title's chapters."""
    import struct
    b = bytearray(2048 * 3)
    b[:12] = b"DVDVIDEO-VTS"
    struct.pack_into(">III", b, 0xC4, rng.randint(0, 4000), 1, 2)
    ptt = bytearray(struct.pack(">HHI", len(titles), 0, 0) + bytes(4 * len(titles)))
    for k, sectors in enumerate(titles):
        struct.pack_into(">I", ptt, 8 + 4 * k, len(ptt))
        for pg in range(1, len(sectors) + 1):
            ptt += struct.pack(">HH", k + 1, pg)
    struct.pack_into(">I", ptt, 4, len(ptt) - 1)
    b[2048:2048 + len(ptt)] = ptt
    pgcit = bytearray(struct.pack(">HHI", len(titles), 0, 0) + bytes(8 * len(titles)))
    for k, sectors in enumerate(titles):
        struct.pack_into(">I", pgcit, 8 + 8 * k + 4, len(pgcit))
        pgc = bytearray(0xEC)
        cells = [1 + j * rng.choice([1, 1, 2]) for j in range(len(sectors))]
        ncells = max(cells) if cells else 0
        struct.pack_into(">HH", pgc, 0xE6, 0xEC, 0xEC + len(sectors))
        pgc[2], pgc[3] = len(sectors), ncells          # (its programs and cells, counted: §401)
        pgc += bytes(cells)
        cpb = bytearray(24 * ncells)
        for j, c in enumerate(cells):
            struct.pack_into(">I", cpb, 24 * (c - 1) + 8, sectors[j])
        pgcit += pgc + cpb
    b[4096:4096 + len(pgcit)] = pgcit
    return bytes(b)


def _ifos(rng):
    sets = rng.randint(1, 3)
    ifos, tt, at = {}, [], rng.randint(0, 2000)
    for v in range(1, sets + 1):
        titles = []
        for _ in range(rng.randint(1, 3)):
            n = rng.randint(1, 8)
            starts = sorted(rng.sample(range(0, 2_400_000), n))
            starts[0] = 0
            titles.append(starts)
        ifos[f"VTS_{v:02d}_0.IFO"] = _vts_ifo(rng, titles)
        for k in range(len(titles)):
            tt.append((v, k + 1, at))
        at += rng.randint(1_000, 400_000)
    import struct
    vmg = bytearray(2048 * 2)
    vmg[:12] = b"DVDVIDEO-VMG"
    struct.pack_into(">I", vmg, 0xC4, 1)
    struct.pack_into(">HHI", vmg, 2048, len(tt), 0, 8 + 12 * len(tt) - 1)
    for k, (v, ttn, start) in enumerate(tt):
        o = 2048 + 8 + 12 * k
        vmg[o + 6], vmg[o + 7] = v, ttn
        struct.pack_into(">I", vmg, o + 8, start)
    ifos["VIDEO_TS.IFO"] = bytes(vmg)
    return ifos


def _damage(rng, data):
    b = bytearray(data)
    how = rng.randint(0, 3)
    if how == 0:
        for _ in range(rng.randint(1, 6)):
            k = rng.choice([0xC4, 0xC8, 0xCC, 2048, 2048 + 4, 2048 + 8, 4096 + 8 + 4, 4096 + 0xEC, 4096 + 0xEE]
                           + [rng.randint(0, len(b) - 1)])
            if k < len(b):
                b[k] = rng.randint(0, 255)
    elif how == 1:
        del b[rng.randint(0, len(b)):]
    elif how == 2:
        b[rng.randint(0, 11)] ^= 0x20
    else:
        k = rng.randint(min(2048, len(b) - 1), len(b) - 1)
        b[k:k + 4] = bytes(4)
    return bytes(b)


def layerbreak_cases(rng):
    """Chapters read from made-up IFO files (one to three titlesets, chapters
    spread over the disc) and damaged ones (bytes changed, cut short, a
    wrong identifier, a missing titleset IFO), and the layer break picked:
    the first chapter that works, a chapter asked for, with and without
    moving VIDEO_TS."""
    out = []
    for k in range(700):
        ifos = _ifos(rng)
        if k % 3 == 1:
            name = rng.choice(sorted(ifos))
            ifos[name] = _damage(rng, ifos[name])
        if k % 17 == 5:
            ifos.pop(rng.choice(sorted(ifos)))
        if k % 23 == 7:                                 # (a titleset IFO shorter than its header)
            name = rng.choice(sorted(n for n in ifos if n != "VIDEO_TS.IFO") or ["VTS_01_0.IFO"])
            ifos[name] = ifos.get(name, b"DVDVIDEO-VTS")[:rng.choice([12, 0xC5, 0xC7])]
        if k % 29 == 11:                                # (a program chain, program or cell out of its table)
            name = rng.choice(sorted(n for n in ifos if n != "VIDEO_TS.IFO") or ["VTS_01_0.IFO"])
            if name in ifos and len(ifos[name]) > 4096 + 0x200:
                b = bytearray(ifos[name])
                b[rng.choice([2048 + 13, 2048 + 15, 4096 + 0x10 + 2, 4096 + 0x10 + 0xEC])] = rng.choice([0, 9, 255])
                ifos[name] = bytes(b)
        total = rng.choice([rng.randint(2_000_000, 4_300_000), rng.randint(0, 2_300_000), 2_295_104, 2_295_105])
        want = rng.choice([None, None, [1, 1, 2], [1, 2, 1], [2, 1, 3], [9, 9, 9], [1, 1]])
        out.append(C("layerbreak.read", {n: v.hex() for n, v in ifos.items()}, total, want, rng.random() < 0.5))
    return out


def _dir_record(name, lba, size, is_dir, le=None):
    """An ISO 9660 directory record: both-endian sector and size (the
    little-endian halves may be given apart: a damaged image)."""
    import struct
    le_lba, le_size = le or (lba, size)
    n = 33 + len(name)
    n += n % 2
    r = bytearray(n)
    r[0] = n
    struct.pack_into("<I", r, 2, le_lba)
    struct.pack_into(">I", r, 6, lba)
    struct.pack_into("<I", r, 10, le_size)
    struct.pack_into(">I", r, 14, size)
    r[25] = 2 if is_dir else 0
    r[32] = len(name)
    r[33:33 + len(name)] = name
    return bytes(r)


def _iso_image(rng, ifos, damage=False):
    """A small ISO 9660 image holding VIDEO_TS with the IFO files (and a
    VOB, and AUDIO_TS): the volume descriptor at sector 16, the root at
    18, VIDEO_TS at 19, the files after. Damaged: names in lower case or
    without ";1", the halves of a field apart, a record too short, bytes
    flipped, the image cut short."""
    import struct
    names = sorted(ifos) + ["VTS_01_1.VOB"]
    data = dict(ifos, **{"VTS_01_1.VOB": bytes(rng.randint(0, 5000))})
    at, place = 20, {}
    for n in names:
        place[n] = (at, len(data[n]))
        at += (len(data[n]) + 2047) // 2048
    def ident(n):
        r = rng.random() if damage else 1
        return (n.lower() if r < 0.1 else n if r < 0.2 else n + ";1").encode()
    vts = _dir_record(b"\x00", 19, 2048, True) + _dir_record(b"\x01", 18, 2048, True)
    for n in names:
        lba, size = place[n]
        le = (lba + rng.choice([0, 1]), size) if damage and rng.random() < 0.1 else None
        vts += _dir_record(ident(n), lba, size, False, le)
    root = _dir_record(b"\x00", 18, 2048, True) + _dir_record(b"\x01", 18, 2048, True)
    if rng.random() < 0.3:
        root += _dir_record(b"AUDIO_TS", 30, 2048, True)
    root += _dir_record(rng.choice([b"VIDEO_TS", b"VIDEO_TS", b"video_ts"]) if damage else b"VIDEO_TS", 19,
                        rng.choice([2048, len(vts)]), True)
    img = bytearray(2048 * at)
    pvd = bytearray(2048)
    pvd[:7] = b"\x01CD001\x01"
    pvd[156:190] = _dir_record(b"\x00", 18, 2048, True)
    img[16 * 2048:17 * 2048] = pvd
    img[18 * 2048:18 * 2048 + len(root)] = root
    img[19 * 2048:19 * 2048 + len(vts)] = vts
    for n in names:
        lba, size = place[n]
        img[lba * 2048:lba * 2048 + size] = data[n]
    if damage:
        how = rng.randint(0, 4)
        if how == 0:
            for _ in range(rng.randint(1, 4)):
                k = rng.choice([16 * 2048 + rng.randint(0, 6), 16 * 2048 + 156 + rng.randint(0, 33),
                                18 * 2048 + rng.randint(0, 120), 19 * 2048 + rng.randint(0, 300)])
                img[k] = rng.randint(0, 255)
        elif how == 1:
            del img[rng.randint(0, len(img)):]
        elif how == 2:
            k = 19 * 2048 + rng.choice([68, 136, 200])
            img[k] = rng.randint(1, 32)
        elif how == 3:
            k = 19 * 2048 + rng.randint(0, 300)
            img[k:k + 40] = bytes(40)
    return bytes(img)


def _with_counts(rng, ifos):
    """The VMG's title table given each title's chapter count (as
    request.dvd_chapters checks it against the titleset's table)."""
    import struct
    vmg = bytearray(ifos["VIDEO_TS.IFO"])
    count = struct.unpack_from(">H", vmg, 2048)[0]
    for k in range(count):
        o = 2048 + 8 + 12 * k
        name = f"VTS_{vmg[o + 6]:02d}_0.IFO"
        vts = ifos.get(name)
        n = 0
        if vts:
            ptt = struct.unpack_from(">I", vts, 0xC8)[0] * 2048
            m, _, end = struct.unpack_from(">HHI", vts, ptt)
            offs = struct.unpack_from(f">{m}I", vts, ptt + 8)
            j = vmg[o + 7] - 1
            if 0 <= j < m:
                n = ((offs[j + 1] if j + 1 < m else end + 1) - offs[j]) // 4
        if rng.random() < 0.05:
            n += 1
        struct.pack_into(">H", vmg, o + 2, n)
    return dict(ifos, **{"VIDEO_TS.IFO": bytes(vmg)})


def iso_cases(rng, folder=None):
    """DVD images (step 4, §402): layerbreak.iso_video_ts and iso_chapters
    (the big-endian halves of the directory records), request.dvd_chapters
    (batch's reader: the little-endian halves), on whole and damaged
    images and IFO files; and layerbreak.read_folder on VIDEO_TS folders."""
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-iso")
    os.makedirs(folder, exist_ok=True)
    out = []
    for k in range(300):
        ifos = _with_counts(rng, _ifos(rng))
        if k % 4 == 1:
            name = rng.choice(sorted(ifos))
            ifos[name] = _damage(rng, ifos[name])
        if k % 19 == 5:
            ifos.pop(rng.choice(sorted(ifos)))
        path = os.path.join(folder, f"disc{k}.iso")
        with open(path, "wb") as f:
            f.write(_iso_image(rng, ifos, damage=k % 3 == 2))
        out.append(C("layerbreak.iso", path))
        out.append(C("request.dvd_chapters", path))
    for k in range(40):
        ifos = _ifos(rng)
        d = os.path.join(folder, f"folder{k}", "VIDEO_TS")
        os.makedirs(d, exist_ok=True)
        for n, b in ifos.items():
            with open(os.path.join(d, n), "wb") as f:
                f.write(b)
        with open(os.path.join(d, "VTS_01_1.VOB"), "wb") as f:
            f.write(b"x")
        if k % 5 == 1:
            os.makedirs(os.path.join(d, "VTS_09_0.IFO"), exist_ok=True)
        out.append(C("layerbreak.read_folder", d))
    for p in ["missing.iso", "folder0", "disc0.iso/x"]:
        out.append(C("layerbreak.iso", os.path.join(folder, p)))
        out.append(C("request.dvd_chapters", os.path.join(folder, p)))
        out.append(C("layerbreak.read_folder", os.path.join(folder, p)))
    return out


def _png_bytes(rng, minor):
    """A PNG to read: one png4 writes, or one put together here (filters
    of every kind, chunks split, tRNS short, other chunks), whole or
    damaged (bytes flipped, cut, the CRC put right after a change)."""
    import struct
    import zlib
    w, h = rng.randint(1, 40), rng.randint(1, 12)
    depth = rng.choice([1, 2, 4, 8, 8, 3, 16, 0])
    stride = (w * depth + 7) // 8
    raw = bytearray()
    for _ in range(h):
        raw.append(rng.choice([0, 0, 1, 2, 3, 4, 4]) if rng.random() < 0.99 else rng.choice([5, 9]))
        raw += bytes(rng.randrange(256) for _ in range(stride))
    if rng.random() < 0.1:
        raw = raw[:rng.randrange(len(raw) + 1)]

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    n = rng.randint(1, 16)
    out = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", w, h, depth, rng.choice([3, 3, 3, 3, 2]), 0, 0, rng.choice([0] * 12 + [1]))
    if rng.random() < 0.03:
        ihdr = ihdr[:rng.randint(0, 12)]
    if rng.random() < 0.97:
        out += chunk(b"IHDR", ihdr)
    out += chunk(b"PLTE", bytes(rng.randrange(256) for _ in range(3 * n + rng.choice([0, 0, 1, 2]))))
    if rng.random() < 0.5:
        out += chunk(b"tRNS", bytes(rng.randrange(256) for _ in range(rng.randint(0, n))))
    if rng.random() < 0.2:
        out += chunk(b"tEXt", b"Comment\x00x")
    z = zlib.compress(bytes(raw), rng.choice([1, 6, 9]))
    k = rng.randint(0, len(z))
    for part in ([z[:k], z[k:]] if rng.random() < 0.3 else [z]):
        out += chunk(b"IDAT", part)
    out += chunk(b"IEND", b"") + rng.choice([b"", b"junk"])
    r = rng.random()
    b = bytearray(out)
    if r < 0.1:
        b[rng.randrange(len(b))] ^= 1 << rng.randrange(8)
    elif r < 0.15:
        b = b[:rng.randrange(len(b))]
    elif r < 0.18:
        b[:8] = b"\x89PNG\r\n\x1a\x0b"
    return bytes(b)


def png4_cases(rng):
    """png4 (step 4, §402): canvases drawn on (rectangles filled and
    stroked, partly or wholly off the canvas, masks from gray frames),
    pixels read back (negative places too), encoded with palettes of 1 to
    256 colours at each depth (alpha or not; too many colours, an index
    outside, bad entries); PNGs read (png4's and others, damaged); masks;
    colours' text (good, short, not hex, other scripts' digits)."""
    minor = sys.version_info[1]
    out = []
    for _ in range(500):
        w, h = rng.randint(1, 60), rng.randint(1, 30)
        n = rng.choice([1, 2, 3, 4, 4, 5, 16, 17, 256, 257])
        ops = []
        for _ in range(rng.randint(0, 6)):
            x0, y0 = rng.randint(-10, w + 5), rng.randint(-10, h + 5)
            x1, y1 = x0 + rng.randint(-3, 30), y0 + rng.randint(-3, 20)
            idx = rng.randrange(n) if rng.random() < 0.95 else rng.choice([256, -1, 300])
            r = rng.random()
            if r < 0.5:
                ops.append(["fill", x0, y0, x1, y1, idx])
            elif r < 0.8:
                ops.append(["stroke", x0, y0, x1, y1, idx, rng.choice([1, 2, 3, 0, -1])])
            else:
                mw, mh = rng.randint(1, 20), rng.randint(1, 10)
                gray = bytes(rng.choice([0, 100, 128, 200, 255]) for _ in range(mw * mh - rng.choice([0] * 9 + [3])))
                ops.append(["mask", gray.hex(), mw, mh, rng.choice([128, 1, 255, 0]), idx])
        palette = [[rng.randrange(256) for _ in range(rng.choice([3, 3, 4, 4, 4]))] for _ in range(n)]
        if rng.random() < 0.05:
            palette[rng.randrange(n)] = rng.choice([[1, 2], [256, 0, 0], [0, 0, 0, 300], [-1, 0, 0]])
        if rng.random() < 0.03:
            palette = []
        depth = rng.choice([None] * 6 + [0, 1, 2, 4, 8, 3, 5, 16, -1])
        gets = [rng.randint(-5, w + 2), rng.randint(-3, h + 2)] * rng.randint(0, 3)
        out.append(C("png4.draw", w, h, rng.choice([0] * 20 + [1, 255, 256]), ops, palette, depth, gets, minor))
    for w, h in [(0, 1), (1, 0), (-1, 5)]:
        out.append(C("png4.draw", w, h, 0, [], [[0, 0, 0]], None, [], minor))
    for _ in range(600):
        out.append(C("png4.read", _png_bytes(rng, minor).hex()))
    for data in [b"", b"\x89PNG\r\n\x1a\n", b"\x89PNG\r\n\x1a\n\x00\x00"]:
        out.append(C("png4.read", data.hex()))
    for _ in range(100):
        mw, mh = rng.randint(0, 20), rng.randint(0, 8)
        gray = bytes(rng.randrange(256) for _ in range(max(0, mw * mh - rng.choice([0] * 8 + [1, 5]))))
        out.append(C("png4.mask", gray.hex(), mw, mh, rng.choice([128, 0, 1, 255, 256])))
    for v in ["#ff8000", "#FF8000CC", "ff8000", "##ff8000", "#ff800", "#ff8000c", "#zz8000", "#+f-f0f",
              "# f 0 0", "#١٢3456", "#f_f000", "#0x0000", "#ＦＦ0000", "", "#", "#12345678", "#-1-2-3",
              "#__0000", "#ffffff\n", "#\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9"]:
        out.append(C("png4.parse_color", v))
    return out


def _font_bytes(rng):
    """A font file's bytes as fontcheck reads them: a table directory and
    a cmap with format 4 and/or 12 subtables (deltas, glyph id arrays,
    groups at glyph 0), in a collection or not; damaged (cut short, the
    magic wrong, no cmap, no Unicode subtable, offsets past the end)."""
    import struct
    segs = []
    cp = rng.randint(0, 200)
    for _ in range(rng.randint(0, 6)):
        s = cp + rng.randint(0, 300)
        e = s + rng.randint(-1, 80)
        segs.append((s, e))
        cp = max(s, e) + 1
    n = len(segs) + 1
    ends = [e for _, e in segs] + [0xFFFF]
    starts = [s for s, _ in segs] + [0xFFFF]
    deltas = [rng.choice([0, 1, -s & 0xFFFF, rng.randint(-200, 200)]) for s, _ in segs] + [1]
    ros, glyphs = [], []
    for i, (s, e) in enumerate(segs):
        if rng.random() < 0.3 and e >= s:
            ros.append(2 * (n - i) + 2 * len(glyphs))
            glyphs += [rng.choice([0, 1, 5, 9]) for _ in range(e - s + 1)]
        else:
            ros.append(0)
    ros.append(0)
    f4 = struct.pack(">HHHHHHH", 4, 0, 0, 2 * n, 0, 0, 0) + struct.pack(f">{n}H", *ends) + b"\x00\x00"
    f4 += struct.pack(f">{n}H", *starts) + struct.pack(f">{n}h", *[d - 65536 if d > 32767 else d for d in deltas])
    f4 += struct.pack(f">{n}H", *ros) + struct.pack(f">{len(glyphs)}H", *glyphs)
    groups = [(rng.randint(0, 0x2FFFF), rng.randint(0, 300), rng.choice([0, 1, 7])) for _ in range(rng.randint(0, 6))]
    f12 = struct.pack(">HHIII", 12, 0, 0, 0, len(groups)) + b"".join(struct.pack(">III", s, s + d, g)
                                                                    for s, d, g in groups)
    subs = []
    kinds = rng.choice([["4"], ["12"], ["4", "12"], ["12", "4"], ["6"], []])
    keys = {"4": rng.choice([(3, 1), (0, 3), (0, 4)]), "12": rng.choice([(3, 10), (0, 4), (0, 6)]), "6": (1, 0)}
    body = b""
    for k in kinds:
        sub = {"4": f4, "12": f12, "6": struct.pack(">HHH", 6, 0, 0)}[k]
        subs.append((keys[k], len(body)))
        body += sub
    if rng.random() < 0.1:
        subs.append(((3, 1), 60000))
    cmap = struct.pack(">HH", 0, len(subs))
    head = 4 + 8 * len(subs)
    cmap += b"".join(struct.pack(">HHI", p, e, head + o) for (p, e), o in subs) + body
    tags = [b"head", b"cmap"] if rng.random() < 0.93 else [b"head"]
    font = bytearray(rng.choice([b"\x00\x01\x00\x00", b"OTTO", b"true", b"wOFF"]) + struct.pack(">HHHH", len(tags), 0, 0, 0))
    at = 12 + 16 * len(tags)
    for t in tags:
        data = cmap if t == b"cmap" else bytes(54)
        font += struct.pack(">4sIII", t, 0, at, len(data))
        at += len(data)
    for t in tags:
        font += cmap if t == b"cmap" else bytes(54)
    if rng.random() < 0.2:
        font = b"ttcf" + struct.pack(">HHII", 1, 0, 1, 16) + font
        if rng.random() < 0.3:
            font = font[:12] + struct.pack(">I", 999) + font[16:]
    r = rng.random()
    if r < 0.1:
        font = font[:rng.randrange(len(font) + 1)]
    elif r < 0.15:
        font = bytearray(font)
        font[rng.randrange(len(font))] = rng.randrange(256)
    return bytes(font)


FONT_TEXT = ["Hello", "ABC xyz", "発表会 2026", "é\u0301", "\u3000\t\n", "", "🎂", "Ａ", "\x00", "ÿĀ", "\U0002f800"]


def fontcheck_cases(rng, folder=None):
    """fontcheck (step 4, §402): made-up font files (formats 4 and 12,
    collections, damaged), and the fonts installed here if any: coverage
    (its ranges, code points in it) and the characters of texts missing."""
    import glob
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-fontcheck")
    os.makedirs(folder, exist_ok=True)
    out = []
    paths = []
    for k in range(400):
        path = os.path.join(folder, f"font{k}.ttf")
        with open(path, "wb") as f:
            f.write(_font_bytes(rng))
        paths.append(path)
    installed = sorted(glob.glob("/usr/share/fonts/**/*.[ot]t[fc]", recursive=True))[:8]
    for path in paths + installed + [os.path.join(folder, "gone.ttf"), folder]:
        probes = [rng.randint(0, 0x30000) for _ in range(20)] + [32, 65, 0x3042, 0xFFFF, 0x10000]
        out.append(C("fontcheck.coverage", path, probes))
        out.append(C("fontcheck.missing", path, "".join(rng.sample(FONT_TEXT, 3))))
    return out


def space_cases(rng):
    """space.check on made-up disks: folders that are there or not yet
    (measured at the nearest one above), several on one disk added up, a
    disk that cannot be asked, too little space (refused) and a little
    (warned), a hidden folder (the one it is in is named; §514); gb on
    amounts around each rounding."""
    out = []
    folders = ["/", "/work", "/work/out", "/work/out/disc", "/media/usb", "/media/usb/build", "/tmp",
               "/work/.oncemore-cache", "/work/out/.DISC.oncemore-build/disc", "/.hidden"]
    for _ in range(800):
        disks = {}
        for f in rng.sample(folders, rng.randint(0, len(folders))):
            disks[f] = {"dev": rng.choice([1, 2, 3, None]), "free": rng.choice(
                [rng.randint(0, 50 * 10 ** 9), 10 ** 9, 0, None, 4_700_000_000, 2 ** 62])}
        needs = [[rng.choice(folders + ["/work/out/disc/VIDEO_TS", "/nowhere/x"]),
                  rng.choice([rng.randint(1, 20 * 10 ** 9), 0, None, -5, 4.5e9, 1, True, 999_999_999]),
                  rng.choice(["the encoded titles", "the disc folder", "the image"])]
                 for _ in range(rng.randint(0, 5))]
        out.append(C("space.check", needs, disks))
    for n in [0, 1, 49_999_999, 50_000_000, 150_000_000, 250_000_000, 4.7e9, 1e20, -1e8, 123456789012]:
        out.append(C("space.gb", n))
    return out


# -- step 4 (DECISIONS §402): zlib, XML, namelist ----------------------------------

def _bytes_like(rng, k):
    """Bytes to compress: random over a small or large alphabet, pieces of a
    base repeated (long matches), runs of zeros."""
    alpha = rng.randint(1, 256)
    mode = rng.random()
    if mode < 0.3:
        return bytes(rng.randrange(alpha) for _ in range(k))
    if mode < 0.6:
        base = bytes(rng.randrange(alpha) for _ in range(rng.randint(1, 3000)))
        d = bytearray()
        while len(d) < k:
            d += base[rng.randrange(len(base)):][:rng.randint(1, 300)]
            if rng.random() < 0.3:
                d.append(rng.randrange(256))
        return bytes(d)
    return (bytes(rng.randint(0, 5000)) + bytes(rng.randrange(256) for _ in range(rng.randint(0, k)))
            + bytes([1, 2] * rng.randint(0, k)))


def zlib_cases(rng):
    """zlib.compress at the levels oncemore uses (6: zipfile; 9: PNG) and
    the others of lazy matching; decompress and decompressobj with a limit
    on whole, damaged, cut and padded streams, and on random bytes."""
    import zlib
    datas = [b"", b"a", b"ab", b"abc", b"aaaa" * 1000, bytes(range(256)) * 300]
    for _ in range(80):
        datas.append(_bytes_like(rng, rng.choice([10, 100, 1000, 40000, 70000])))
    out = []
    for d in datas:
        for level in sorted({6, 9, rng.randint(4, 9)}):
            out.append(C("zlib.compress", d.hex(), level))
        out.append(C("zlib.crc32", d.hex()))
    for d in datas[:50]:
        z = zlib.compress(d, 9)
        out.append(C("zlib.decompress", z.hex()))
        for _ in range(4):
            b = bytearray(z)
            r = rng.random()
            if r < 0.4 and len(b) > 2:
                for _ in range(rng.randint(1, 3)):
                    i = rng.randrange(len(b))
                    b[i] ^= 1 << rng.randrange(8)
            elif r < 0.7:
                b = b[:rng.randrange(len(b) + 1)]
            else:
                b = b + bytes(rng.randrange(256) for _ in range(rng.randint(1, 20)))
            out.append(C("zlib.decompress", bytes(b).hex()))
            m = rng.choice([1, len(d), max(1, len(d) - 1), len(d) + 5, 100])
            out.append(C("zlib.decompressobj", bytes(b).hex(), m))
    for _ in range(200):
        b = bytes(rng.randrange(256) for _ in range(rng.randint(0, 60)))
        if rng.random() < 0.7:
            b = b"\x78\x9c" + b
        out.append(C("zlib.decompress", b.hex()))
        out.append(C("zlib.decompressobj", b.hex(), 50))
    return out


XML_BASE = [
    '<?xml version="1.0" encoding="UTF-8"?>\n<Chapters>\n  <EditionEntry>\n    <EditionFlagDefault>1'
    '</EditionFlagDefault>\n    <ChapterAtom>\n      <ChapterTimeStart>00:00:00.000000000</ChapterTimeStart>\n'
    '      <ChapterDisplay>\n        <ChapterString>Opening &amp; intro</ChapterString>\n'
    '      </ChapterDisplay>\n    </ChapterAtom>\n  </EditionEntry>\n</Chapters>\n',
    '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><bookViews>'
    '<workbookView activeTab="1"/></bookViews><sheets><sheet name="A&amp;B" sheetId="1" r:id="rId1"/>'
    '<sheet name=\'x\' state="hidden" r:id="rId2"/></sheets></workbook>',
    '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="3"><si><t>桜組</t></si>'
    '<si><r><t>A</t></r><r><t xml:space="preserve"> B </t></r><rPh sb="0" eb="1"><t>サクラ</t></rPh></si>'
    '<si><t>x_x000D_y</t></si></sst>',
    '<!-- c --><?pi data?>\r\n<a b="1&#10;2&#x41;" c=\'&lt;&gt;&quot;&apos;\'>t<![CDATA[<raw> & ]]]]><b/>'
    'tail\r\n<c>&#233;</c><!--x--><?p?></a>\n<!-- after -->\n',
    '<root><x:y xmlns:x="urn:a" x:k="v" k="w"><z xmlns="urn:b"><w xmlns=""/></z></x:y></root>',
]
XML_BITS = list('<>&/"\'= x]!-?;#:\t\r\n\x01é') + [
    "]]>", "&foo;", "&#0;", "&#x41;", "<!--", "-->", "<?xml version='1.0'?>", "<![CDATA[", "</a>", "<b>",
    "xmlns:p=''", " p:q='1'", "<p:r/>", "&amp", "&#", "xmlns:xml='urn:x'", "xmlns:xmlns='urn:y'",
    " encoding='latin-1'", " standalone='no'", "\ufeff"]


def xml_cases(rng):
    """ElementTree.fromstring (expat) on the XML oncemore reads (chapter
    files, workbook parts) and thousands of damaged copies: the tree, or
    the ParseError's words and place. As text and as bytes (UTF-8 and
    UTF-16 with a byte order mark, broken UTF-8). No DOCTYPE (not ported:
    nothing oncemore reads has one) and no NUL (expat's place for it
    differs by version)."""
    out = [C("xml.fromstring", b, False) for b in XML_BASE]
    for k in range(1500):
        d = rng.choice(XML_BASE)
        for _ in range(rng.choice([1, 1, 1, 2, 3])):
            r = rng.random()
            i = rng.randrange(len(d) + 1)
            if r < 0.35:
                d = d[:i] + rng.choice(XML_BITS) + d[i:]
            elif r < 0.6:
                d = d[:i] + d[i + rng.randint(1, 3):]
            elif r < 0.75:
                d = d[:i]
            else:
                j = rng.randrange(len(d) + 1)
                d = d[:i] + d[min(i, j):max(i, j)] + d[i:]
        if k % 4 == 0:
            raw = d.encode("utf-8", "surrogatepass")
            if k % 16 == 0:
                raw = rng.choice([b"\xef\xbb\xbf" + raw, raw[:rng.randrange(len(raw) + 1)] + b"\xff" + raw])
            out.append(C("xml.fromstring", raw.hex(), True))
        else:
            out.append(C("xml.fromstring", d, False))
    return out


LIST_NAMES = ["桜組", "Team A", "ひまわり", "ｶﾀｶﾅ組", "Ｆｕｌｌ", "A, B", 'say "hi"', "line\nbreak", "  spaced  ",
         "é", "3-1", "10:30", "", " ", "No.", "1", "2.0", "-4.0", "x_x000D_y", "名前", "チーム名"]
LIST_HEADS = ["チーム名", "チーム名（出演順）", "Team:", "ＮＡＭＥ", "name (A-Z)", "No.", "ﾁｰﾑ名", "曲名", "演目",
         "notes", "Title", "チーム", "", "出演者名 :"]


def _nl_table(rng):
    rows = []
    if rng.random() < 0.8:
        rows.append([rng.choice(LIST_HEADS) for _ in range(rng.randint(1, 4))])
    if rng.random() < 0.2:
        rows.insert(0, [rng.choice(LIST_NAMES + LIST_HEADS)])
    for _ in range(rng.randint(0, 12)):
        rows.append([rng.choice(LIST_NAMES) for _ in range(rng.randint(0, 4))])
    return rows


def _csv_bytes(rng, rows):
    import csv
    import io
    buf = io.StringIO(newline="")
    delim = rng.choice([",", ",", "\t", ";"])
    csv.writer(buf, delimiter=delim, lineterminator=rng.choice(["\r\n", "\n", "\r"]),
               quoting=rng.choice([csv.QUOTE_MINIMAL, csv.QUOTE_ALL])).writerows(rows)
    text = buf.getvalue()
    r = rng.random()
    if r < 0.1:
        text = text.replace('"', "", 1)                   # (a quote left open or stray)
    elif r < 0.15:
        text = text + '"' + "x" * rng.choice([10, 131073])
    elif r < 0.2:
        text = 'a"b,c\n' + text
    enc = rng.choice(["utf-8", "utf-8", "utf-8-sig", "cp932", "utf-16", "utf-16-be-bom", "latin-1"])
    if enc == "utf-16-be-bom":
        raw = b"\xfe\xff" + text.encode("utf-16-be")
    else:
        try:
            raw = text.encode(enc)
        except UnicodeEncodeError:
            raw = text.encode("utf-8")
    r = rng.random()
    if r < 0.05:
        raw = raw[:rng.randrange(len(raw) + 1)]
    elif r < 0.1:
        raw = rng.choice([b"\xff\xfe", b"\xef\xbb\xbf\xef\xbb\xbf", b"\x81", b"\xff\xfe\x00"]) + raw
    elif r < 0.13:
        raw = b"\xef\xbb\xbf"
    return raw


def _nl_cell(rng, ref, value, shared, dated):
    """A <c> of a sheet: a shared string, an inline one, a number, a date."""
    r = f' r="{ref}"' if ref else ""
    if value is None:
        return f"<c{r}/>"
    kind = rng.random()
    v = _nl_esc(value)
    if kind < 0.5:
        shared.append(value)
        return f'<c{r} t="s"><v>{len(shared) - 1}</v></c>'
    if kind < 0.7:
        return f'<c{r} t="inlineStr"><is><t>{v}</t></is></c>'
    if kind < 0.8:
        return f'<c{r} t="str"><v>{v}</v></c>'
    num = rng.choice(["45000", "45000.0", "-3.0", "0.4375", "12", "1e3"])
    s = f' s="{rng.choice(dated + [0, 0])}"' if dated else ""
    return f'<c{r}{s}><v>{num}</v></c>'


def _nl_esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _nl_letters(col):
    out = ""
    col += 1
    while col:
        col, r = divmod(col - 1, 26)
        out = chr(65 + r) + out
    return out


def _xlsx_parts(rng, rows):
    """A workbook's parts: one to three sheets (hidden ones, an active tab),
    shared strings with readings, styles with date formats."""
    M = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    REL = "http://schemas.openxmlformats.org/package/2006/relationships"
    n = rng.randint(1, 3)
    shared = []
    dated = rng.sample([1, 2, 3], rng.randint(0, 2))
    sheets, parts = [], {}
    for k in range(n):
        lines = []
        table = rows if k == n - 1 or rng.random() < 0.3 else _nl_table(rng)
        for i, row in enumerate(table, 1):
            hidden = ' hidden="1"' if rng.random() < 0.08 else ""
            rr = f' r="{i}"' if rng.random() < 0.9 else ""
            cells = []
            for j, value in enumerate(row):
                if rng.random() < 0.1:
                    value = None
                ref = _nl_letters(j + rng.choice([0, 0, 0, 1])) + str(i) if rng.random() < 0.85 else ""
                cells.append(_nl_cell(rng, ref, value, shared, dated))
            lines.append(f"<row{rr}{hidden}>{''.join(cells)}</row>")
        parts[f"xl/worksheets/sheet{k + 1}.xml"] = (f'<worksheet xmlns="{M}"><sheetData>{"".join(lines)}'
                                                    "</sheetData></worksheet>")
        state = rng.choice(["", "", "", ' state="hidden"', ' state="veryHidden"'])
        sheets.append(f'<sheet name="{_nl_esc(rng.choice(LIST_HEADS + ["Sheet1"]))}" sheetId="{k + 1}"{state} '
                      f'r:id="rId{k + 1}"/>')
    view = ""
    if rng.random() < 0.6:
        view = f'<bookViews><workbookView activeTab="{rng.choice(["0", "1", "2", "5", "-1", "x", ""])}"/></bookViews>'
    parts["xl/workbook.xml"] = f'<workbook xmlns="{M}" xmlns:r="{R}">{view}<sheets>{"".join(sheets)}</sheets></workbook>'
    rels = "".join(f'<Relationship Id="rId{k + 1}" Type="{R}/worksheet" '
                   f'Target="{rng.choice(["", "/xl/"])}worksheets/sheet{k + 1}.xml"/>' for k in range(n))
    parts["xl/_rels/workbook.xml.rels"] = f'<Relationships xmlns="{REL}">{rels}</Relationships>'
    si = "".join(rng.choice([f"<si><t>{_nl_esc(s)}</t></si>",
                             f"<si><r><t>{_nl_esc(s[:1])}</t></r><r><t>{_nl_esc(s[1:])}</t></r>"
                             f"<rPh sb=\"0\" eb=\"1\"><t>ヨミ</t></rPh></si>"]) for s in shared)
    parts["xl/sharedStrings.xml"] = f'<sst xmlns="{M}">{si}</sst>'
    fmts = rng.choice(["", '<numFmts><numFmt numFmtId="164" formatCode="yyyy/m/d"/>'
                           '<numFmt numFmtId="165" formatCode="&quot;d&quot;0"/>'
                           '<numFmt numFmtId="166" formatCode="[Red]0;\\d"/></numFmts>'])
    xfs = "".join(f'<xf numFmtId="{rng.choice(["0", "14", "22", "49", "164", "165", "166", "57", ""])}"/>'
                  for _ in range(4))
    parts["xl/styles.xml"] = f'<styleSheet xmlns="{M}">{fmts}<cellXfs>{xfs}</cellXfs></styleSheet>'
    if rng.random() < 0.3:
        del parts["xl/styles.xml"]
    if rng.random() < 0.2 and not shared:
        del parts["xl/sharedStrings.xml"]
    return parts


def _break_parts(rng, parts):
    r = rng.random()
    names = sorted(parts)
    name = rng.choice(names)
    if r < 0.3:
        del parts[name]
    elif r < 0.7:
        text = parts[name]
        i = rng.randrange(len(text) + 1)
        parts[name] = text[:i] + rng.choice(XML_BITS + ['<c r="1A"><v>1</v></c>', '<v/>', "<v>-1</v>",
                                                        '<numFmt formatCode="d"/>', "<Relationship Id='rId1'/>",
                                                        '<c t="s"><v>99</v></c>', "<v>x</v>"]) + text[i:]
    else:
        parts[name] = parts[name].replace("rId1", rng.choice(["rId9", "", "rId2"]), 1)
    return parts


def _zip_bytes(rng, parts):
    import io
    import zipfile
    buf = io.BytesIO()
    method = rng.choice([zipfile.ZIP_DEFLATED, zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED])
    with zipfile.ZipFile(buf, "w", method) as z:
        for name, text in parts.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = method
            z.writestr(info, text.encode("utf-8") if isinstance(text, str) else text)
    return buf.getvalue()


def _break_zip(rng, raw):
    b = bytearray(raw)
    r = rng.random()
    if r < 0.3:
        return bytes(b[:rng.randrange(len(b) + 1)])
    if r < 0.6:
        for _ in range(rng.randint(1, 4)):
            i = rng.randrange(len(b))
            b[i] ^= 1 << rng.randrange(8)
        return bytes(b)
    if r < 0.8:
        return bytes(rng.randrange(256) for _ in range(rng.randint(0, 40))) + bytes(b)
    return b"PK\x03\x04" + bytes(b[rng.randrange(len(b)):])


def namelist_cases(rng, folder=None):
    """namelist.read on files written here: CSV (UTF-8 with and without a
    BOM, UTF-16, Shift_JIS, Latin-1 that is neither, tabs, quotes left
    open, a field over the limit, cut and padded) and workbooks (shared,
    inline and number cells, dates by style, hidden rows and sheets, the
    active tab, readings, cells without a reference), whole and broken
    (parts missing or damaged, the zip cut or flipped); the names or the
    error with its hint, as named or under another name; sheet_name; the
    heading of a cell; the template written."""
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-namelist")
    os.makedirs(folder, exist_ok=True)
    out = []

    def put(name, raw):
        path = os.path.join(folder, name)
        if raw is None:
            os.makedirs(path, exist_ok=True)
        else:
            with open(path, "wb") as f:
                f.write(raw)
        return path

    for k in range(260):
        raw = _csv_bytes(rng, _nl_table(rng))
        path = put(f"case{k}{rng.choice(['.csv', '.csv', '.txt', '.CSV'])}", raw)
        out.append(C("namelist.read", path, rng.choice([None, None, "", "お名前.csv"])))
    for k in range(300):
        parts = _xlsx_parts(rng, _nl_table(rng))
        if k % 3 == 1:
            parts = _break_parts(rng, parts)
        raw = _zip_bytes(rng, parts)
        if k % 7 == 3:
            raw = _break_zip(rng, raw)
        path = put(f"book{k}{rng.choice(['.xlsx', '.xlsx', '.xlsm', '.XLSX'])}", raw)
        out.append(C("namelist.read", path, rng.choice([None, "名簿.xlsx"])))
        out.append(C("namelist.sheet_name", path))
    # (the faults DECISIONS §402 lists: a text of BOMs only, a relationship
    # without a target, a number format without an id, an empty shared-string
    # index, a negative one, a reference without letters, a negative active tab)
    M = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    REL = "http://schemas.openxmlformats.org/package/2006/relationships"
    def book(sheet, rels=None, styles=None, wb=None):
        parts = {"xl/workbook.xml": wb or f'<workbook xmlns="{M}" xmlns:r="{R}"><sheets><sheet name="a" r:id="rId1"/>'
                                          "</sheets></workbook>",
                 "xl/_rels/workbook.xml.rels": rels or f'<Relationships xmlns="{REL}"><Relationship Id="rId1" '
                                                       'Target="worksheets/sheet1.xml"/></Relationships>',
                 "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{M}"><sheetData>{sheet}</sheetData></worksheet>',
                 "xl/sharedStrings.xml": f'<sst xmlns="{M}"><si><t>A</t></si><si><t>B</t></si></sst>'}
        if styles:
            parts["xl/styles.xml"] = styles
        return _zip_bytes(rng, parts)
    faults = [("doctype.xlsx", _zip_bytes(rng, {
                  "xl/workbook.xml": f'<!DOCTYPE w [<!ENTITY a "b">]><workbook xmlns="{M}"/>'})),   # (§537)
              ("boms.csv", b"\xef\xbb\xbf\xef\xbb\xbf"), ("boms2.csv", b"\xef\xbb\xbf\xef\xbb\xbf\r\n"),
              ("notarget.xlsx", book('<row><c><v>1</v></c></row>',
                                     rels=f'<Relationships xmlns="{REL}"><Relationship Id="rId1"/></Relationships>')),
              ("noid.xlsx", book('<row><c s="0"><v>1</v></c></row>',
                                 styles=f'<styleSheet xmlns="{M}"><numFmts><numFmt formatCode="d"/></numFmts>'
                                        '<cellXfs><xf numFmtId="0"/></cellXfs></styleSheet>')),
              ("emptyv.xlsx", book('<row><c t="s"><v/></c></row>')),
              ("negshared.xlsx", book('<row><c t="s"><v>-1</v></c></row>')),
              ("ref1a.xlsx", book('<row><c r="1A"><v>x</v></c></row>')),
              ("negtab.xlsx", book('<row><c><v>x</v></c></row>',
                                   wb=f'<workbook xmlns="{M}" xmlns:r="{R}"><bookViews><workbookView activeTab="-1"/>'
                                      '</bookViews><sheets><sheet name="first" r:id="rId1"/><sheet name="last" '
                                      'r:id="rId1"/></sheets></workbook>'))]
    for name, raw in faults + [("none.csv", b""), ("odd.ods", b"x"), ("dir.xlsx", None), ("text.xlsx", b"hello"),
                      ("zip.xlsx", _zip_bytes(rng, {"a.txt": "x"})), ("no-ext", b"a\n")]:
        out.append(C("namelist.read", put(name, raw), None))
        out.append(C("namelist.sheet_name", os.path.join(folder, name)))
    out.append(C("namelist.read", os.path.join(folder, "missing.csv"), "shown.csv"))
    for cell in LIST_HEADS + LIST_NAMES + ["Ｎａｍｅ（ふりがな）", "team :", "(x)", "name ()", "名前 : ", "a\u3000:", "x)("]:
        out.append(C("namelist.heading", cell))
    for col in [0, 1, 25, 26, 27, 51, 52, 701, 702, 16383]:
        out.append(C("namelist.letters", col))
    out.append(C("namelist.write_template", os.path.join(folder, "{impl}", "テンプレート.xlsx")))
    return out


# -- step 5 (DECISIONS §406): fontfaces, psd, splitdisc ---------------------------------

def _sfnt(tables, base=0, magic=b"\x00\x01\x00\x00"):
    """A table directory and its tables ({tag: bytes}, in order), each
    table's offset counted from the file's start (`base`: where the
    directory itself is, in a collection)."""
    import struct
    head = magic + struct.pack(">HHHH", len(tables), 0, 0, 0)
    at = base + 12 + 16 * len(tables)
    recs, body = b"", b""
    for tag, data in tables.items():
        recs += struct.pack(">4sIII", tag, 0, at + len(body), len(data))
        body += data + bytes((-len(data)) % 4)
    return head + recs + body


def _name_table(rng, family, sub):
    import struct
    recs = []
    for nid, text in ((1, family), (2, sub), (16, family), (17, sub)):
        if nid in (16, 17) and rng.random() < 0.6:
            continue
        for pid, eid, lang in rng.sample([(3, 1, 0x409), (3, 1, 0x411), (0, 3, 0), (1, 0, 0), (3, 10, 0x409),
                                          (2, 0, 0)], rng.randint(1, 4)):
            if pid == 1:
                raw = text.encode("mac_roman", "replace")
            else:
                raw = text.encode("utf-16-be")
                if rng.random() < 0.05:
                    raw = raw[:-1] if raw else b"\xd8"        # (an odd byte)
                elif rng.random() < 0.05:
                    raw += b"\xd8\x3d"                        # (a lone surrogate)
            if lang == 0x411 and pid == 3:
                raw = (text + " JP").encode("utf-16-be")
            recs.append((pid, eid, lang, nid, raw))
    rng.shuffle(recs)
    strings = b""
    table = b""
    for pid, eid, lang, nid, raw in recs:
        off = len(strings)
        if rng.random() < 0.03:
            off += 5000                                       # (past the end)
        table += struct.pack(">6H", pid, eid, lang, nid, len(raw), off)
        strings += raw
    return struct.pack(">HHH", 0, len(recs), 6 + len(table)) + table + strings


def _cmap_table(rng, glyphs):
    """A cmap (format 4, sometimes 12 too) mapping printable ASCII, a few
    other characters and some kana to glyphs; `glyphs` is how many there are."""
    import struct
    segs = [(0x20, 0x7E, 1), (0xE9, 0xE9, 96), (0x3042, 0x3093, 97)]
    n = len(segs) + 1
    ends = [e for _, e, _ in segs] + [0xFFFF]
    starts = [s for s, _, _ in segs] + [0xFFFF]
    deltas = [(g - s) & 0xFFFF for s, _, g in segs] + [1]
    ros = [0] * n
    arr = b""
    if rng.random() < 0.4:
        # (the kana through the glyph id array)
        ros[2] = 2 * (n - 2)
        arr = struct.pack(f">{0x3093 - 0x3042 + 1}H", *[(97 + i) % glyphs if i % 7 else 0
                                                        for i in range(0x3093 - 0x3042 + 1)])
        deltas[2] = 0
    f4 = struct.pack(">HHHHHHH", 4, 0, 0, 2 * n, 0, 0, 0) + struct.pack(f">{n}H", *ends) + b"\x00\x00"
    f4 += struct.pack(f">{n}H", *starts) + struct.pack(f">{n}H", *deltas) + struct.pack(f">{n}H", *ros) + arr
    f4 = f4[:2] + struct.pack(">H", len(f4)) + f4[4:]
    subs = [((3, 1), f4)]
    if rng.random() < 0.3:
        groups = [(0x20, 0x7E, 1), (0x1F382, 0x1F382, 3), (0x20000, 0x20010, 5)]
        f12 = struct.pack(">HHIII", 12, 0, 16 + 12 * len(groups), 0, len(groups)) + b"".join(
            struct.pack(">III", *g) for g in groups)
        subs.insert(rng.randint(0, 1), ((3, 10), f12))
    out = struct.pack(">HH", 0, len(subs))
    at = 4 + 8 * len(subs)
    body = b""
    for (pid, eid), sub in subs:
        out += struct.pack(">HHI", pid, eid, at + len(body))
        body += sub
    return out + body


def _value(fmt, xadv, rng):
    import struct
    out = b""
    for bit in range(8):
        if fmt & (1 << bit):
            out += struct.pack(">h", xadv if bit == 2 else rng.randint(-50, 50))
    return out


def _coverage(rng, glyphs):
    import struct
    glyphs = sorted(set(glyphs))
    if rng.random() < 0.5:
        return struct.pack(">HH", 1, len(glyphs)) + struct.pack(f">{len(glyphs)}H", *glyphs)
    ranges, idx = [], 0
    for g in glyphs:
        if ranges and ranges[-1][1] == g - 1:
            ranges[-1][1] = g
        else:
            ranges.append([g, g, idx])
        idx += 1
    return struct.pack(">HH", 2, len(ranges)) + b"".join(struct.pack(">3H", *r) for r in ranges)


def _classdef(rng, classes):
    """{glyph: class} as format 1 or 2."""
    import struct
    if not classes:
        return struct.pack(">HHH", 1, 0, 0)
    lo, hi = min(classes), max(classes)
    if rng.random() < 0.5:
        return struct.pack(">HHH", 1, lo, hi - lo + 1) + struct.pack(
            f">{hi - lo + 1}H", *[classes.get(g, 0) for g in range(lo, hi + 1)])
    items = sorted(classes.items())
    return struct.pack(">HH", 2, len(items)) + b"".join(struct.pack(">3H", g, g, c) for g, c in items)


def _pairpos(rng, pairs):
    """A PairPos subtable (format 1 or 2) for {(left, right): x advance}."""
    import struct
    vf1 = rng.choice([4, 5, 7, 0x44, 0, 6])
    vf2 = rng.choice([0, 0, 4, 1])
    s1, s2 = len(_value(vf1, 0, rng)), len(_value(vf2, 0, rng))
    firsts = sorted({a for a, _ in pairs})
    if rng.random() < 0.55 or not pairs:
        cov = _coverage(rng, firsts)
        sets = []
        for a in firsts:
            seconds = sorted((b, v) for (x, b), v in pairs.items() if x == a)
            body = struct.pack(">H", len(seconds)) + b"".join(
                struct.pack(">H", b) + _value(vf1, v, rng) + _value(vf2, 0, rng) for b, v in seconds)
            sets.append(body)
        head = 10 + 2 * len(sets)
        out = struct.pack(">HHHHH", 1, 0, vf1, vf2, len(sets))
        at = head
        offs, body = [], b""
        for st in sets:
            offs.append(at + len(body))
            body += st
        cov_at = at + len(body)
        out = struct.pack(">HHHHH", 1, cov_at, vf1, vf2, len(sets)) + b"".join(struct.pack(">H", o) for o in offs)
        return out + body + cov
    c1 = {a: i + 1 for i, a in enumerate(firsts)}
    rights = sorted({b for _, b in pairs})
    c2 = {b: (i % 3) + 1 for i, b in enumerate(rights)}
    n1, n2 = len(firsts) + 1, 4
    recs = b""
    for i in range(n1):
        for j in range(n2):
            v = next((v for (a, b), v in pairs.items() if c1.get(a) == i and c2.get(b) == j), 0)
            recs += _value(vf1, v, rng) + _value(vf2, 0, rng)
    cov = _coverage(rng, firsts)
    cd1, cd2 = _classdef(rng, c1), _classdef(rng, c2)
    base = 16 + len(recs)
    out = struct.pack(">HHHHHHHH", 2, base, vf1, vf2, base + len(cov), base + len(cov) + len(cd1), n1, n2)
    return out + recs + cov + cd1 + cd2


def _gpos_table(rng, pairs):
    import struct
    lookups = []
    for _ in range(rng.randint(1, 3)):
        some = dict(rng.sample(sorted(pairs.items()), min(len(pairs), rng.randint(1, 8)))) if pairs else {}
        subs = [_pairpos(rng, some)]
        if rng.random() < 0.3:
            subs.append(_pairpos(rng, dict(rng.sample(sorted(pairs.items()), min(len(pairs), 3)))))
        kind = rng.choice([2, 2, 9, 1])
        if kind == 9:
            subs = [struct.pack(">HHI", 1, rng.choice([2, 2, 2, 4]), 8) + s for s in subs]
        head = 6 + 2 * len(subs)
        offs, body = [], b""
        for s_ in subs:
            offs.append(head + len(body))
            body += s_
        lookups.append(struct.pack(">HHH", kind, 0, len(subs)) + b"".join(struct.pack(">H", o) for o in offs)
                       + body)
    feats = [(b"kern", list(range(len(lookups))) + ([0] if rng.random() < 0.3 else []))]
    if rng.random() < 0.3:
        feats.insert(0, (b"liga", [0]))
    if rng.random() < 0.1:
        feats = [(b"mark", [0])]
    flist_head = 2 + 6 * len(feats)
    ftabs, fbody = [], b""
    for tag, idx in feats:
        ftabs.append((tag, flist_head + len(fbody)))
        fbody += struct.pack(">HH", 0, len(idx)) + b"".join(struct.pack(">H", i) for i in idx)
    flist = struct.pack(">H", len(feats)) + b"".join(struct.pack(">4sH", t, o) for t, o in ftabs) + fbody
    lhead = 2 + 2 * len(lookups)
    loffs, lbody = [], b""
    for lk in lookups:
        loffs.append(lhead + len(lbody))
        lbody += lk
    llist = struct.pack(">H", len(lookups)) + b"".join(struct.pack(">H", o) for o in loffs) + lbody
    return struct.pack(">IHHH", 0x10000, 10, 10, 10 + len(flist)) + flist + llist


def _kern_table(rng, pairs):
    import struct
    out = b""
    subs = rng.randint(1, 2)
    for k in range(subs):
        items = sorted(pairs.items())[k::subs]
        cov = rng.choice([1, 1, 1, 0, 0x101, 3])
        body = struct.pack(">HHHHHHH", 0, 14 + 6 * len(items), cov, len(items), 0, 0, 0) + b"".join(
            struct.pack(">HHh", a, b, v) for (a, b), v in items)
        out += body
    return struct.pack(">HH", rng.choice([0, 0, 0, 1]), subs) + out


def _face_bytes(rng, family, sub, weight, italic, bold):
    """A font file as fontfaces reads it: head, hhea, hmtx, maybe OS/2 and
    name, a cmap, kerning in a kern table or GPOS (or both, or none)."""
    import struct
    glyphs = rng.choice([150, 200, 40])
    # (drawn apart, so that what other cases draw after a font stays what it was)
    own = random.Random(f"{family} {sub} {weight} {glyphs}")
    head = bytearray(54)
    struct.pack_into(">H", head, 18, rng.choice([1000, 2048, 1000, 0, 1]))
    struct.pack_into(">H", head, 44, (1 if bold else 0) | (2 if italic else 0))
    nmetrics = rng.choice([glyphs, glyphs, 30, 1, 0])
    hhea = bytearray(36)
    struct.pack_into(">hhh", hhea, 4, rng.choice([800, 1900, 0, -5, 1100]), rng.choice([-200, -500, 300, 0]),
                     rng.choice([0, 90, -10, 500]))
    struct.pack_into(">H", hhea, 34, nmetrics)
    hmtx = b"".join(struct.pack(">Hh", rng.choice([500, 600, 250, 1000, 0, 777]), 0) for _ in range(nmetrics))
    hmtx += b"".join(struct.pack(">h", 0) for _ in range(glyphs - nmetrics))
    tables = {b"head": bytes(head), b"hhea": bytes(hhea), b"hmtx": hmtx}
    if rng.random() < 0.85:
        os2 = bytearray(78)
        struct.pack_into(">H", os2, 4, weight)
        struct.pack_into(">H", os2, 62, (0x20 if bold else 0) | (rng.choice([1, 0x200, 0x201]) if italic else 0)
                         | rng.choice([0, 0x40]) | own.choice([0, 0x80]))
        struct.pack_into(">hhh", os2, 68, own.choice([880, 750, 0, 1200]), own.choice([-120, -250, 0]), own.choice([0, 200, -30]))
        tables[b"OS/2"] = bytes(os2)
    if rng.random() < 0.92:
        tables[b"name"] = _name_table(rng, family, sub)
    tables[b"cmap"] = _cmap_table(rng, glyphs)
    pairs = {(rng.randint(1, 100), rng.randint(1, 100)): rng.randint(-120, 60) for _ in range(rng.randint(0, 40))}
    for a, b in [(34, 55), (55, 34), (53, 80), (52, 80)]:          # (A V, V A, T o, To-ish)
        if rng.random() < 0.7:
            pairs[(a, b)] = rng.randint(-150, -20)
    r = rng.random()
    if r < 0.4:
        tables[b"GPOS"] = _gpos_table(rng, pairs)
    elif r < 0.75:
        tables[b"kern"] = _kern_table(rng, pairs)
    elif r < 0.9:
        tables[b"GPOS"] = _gpos_table(rng, pairs)
        tables[b"kern"] = _kern_table(rng, pairs)
    order = list(tables.items())
    rng.shuffle(order)
    tables = dict(order)
    if rng.random() < 0.15:
        face = _sfnt(tables, 16)
        return b"ttcf" + struct.pack(">HHII", 1, 0, 1, 16) + face
    return _sfnt(tables, 0, rng.choice([b"\x00\x01\x00\x00"] * 4 + [b"OTTO", b"true"]))


def _damage_font(rng, data):
    r = rng.random()
    data = bytearray(data)
    if r < 0.35:
        return bytes(data[:rng.randrange(len(data) + 1)])
    for _ in range(rng.randint(1, 6)):
        data[rng.randrange(len(data))] = rng.randrange(256)
    return bytes(data)


FACE_STYLES = [("Regular", 400, False, False), ("Bold", 700, False, True), ("Italic", 400, True, False),
               ("Bold Italic", 700, True, True), ("Light", 300, False, False), ("Black", 900, False, True),
               ("Medium", 500, False, False), ("SemiBold", 600, False, False), ("Thin Italic", 100, True, False)]
FACE_FAMILIES = ["Parity Sans", "Parity Serif", "パリティ明朝", "Ünïcode Gothic", "", "Parity Sans Mono"]
FONT_PROBE_CHARS = "AVATo.,\u3042\u3093\u3094é\U0001F382\U00020005\uffff\x00 ~\u00ff"


def _font_probes(rng):
    chars = "".join(rng.sample(FONT_PROBE_CHARS, 8)) + "".join(chr(rng.randint(0x20, 0x30000)) for _ in range(4))
    chars = "".join(c for c in chars if not 0xD800 <= ord(c) < 0xE000)
    glyphs = [0, 1, 34, 55, 99, 149, 150, 199, 200, 65535, 70000] + [rng.randint(0, 260) for _ in range(5)]
    pairs = [[34, 55], [55, 34], [53, 80], [52, 80], [0, 0], [99999, 3]] + [
        [rng.randint(0, 120), rng.randint(0, 120)] for _ in range(10)]
    texts = []
    for _ in range(3):
        text = "".join(rng.choice(["AVATAR", "To", " ", "あいう", "é", "Wave", ".", "🎂", "VA", "fi"])
                       for _ in range(rng.randint(0, 6)))
        texts.append([text, rng.choice([36, 24.5, 48, 1, 0.5]), rng.choice([0, 0, 1.5, -2, 3]),
                      rng.random() < 0.8, rng.choice(["", "...", "…", "AV"])])
    return {"chars": chars, "glyphs": glyphs, "pairs": pairs, "texts": texts}


def _installed_fonts(limit=10):
    import glob
    found = []
    for pattern in ("/usr/share/fonts/**/*.[ot]t[fc]", "/System/Library/Fonts/**/*.[ot]t[fc]",
                    "/Library/Fonts/**/*.[ot]t[fc]"):
        found += sorted(glob.glob(pattern, recursive=True))
    found = [p for p in found if os.path.getsize(p) < 30_000_000]
    return found[:limit]


def _fc_output(rng, paths):
    lines = []
    for p in paths:
        style = rng.choice(["", ":style=Regular", ":style=Bold,Fett", ": "])
        lines.append(rng.choice(["", "  "]) + p + style)
    if rng.random() < 0.3:
        lines.insert(rng.randint(0, len(lines)), "")
    if rng.random() < 0.2:
        lines.append("/nowhere/missing.ttf: Gone")
    if rng.random() < 0.2:
        lines.append("/etc/hostname:")
    sep = rng.choice(["\n", "\n", "\r\n", "\x85"])
    return sep.join(lines) + rng.choice(["\n", ""])


def fontfaces_cases(rng, folder=None):
    """fontfaces (step 5, §406): font files made up (names in every
    platform's encoding, OS/2 or macStyle, hhea and hmtx, kern tables and
    GPOS pair kerning in both formats, extension lookups, collections),
    damaged copies of them, and the fonts installed here; each read for
    its names and style, glyphs, advances, kerning, extent, line height,
    offsets and cut widths. Families in folders of their faces, with
    fc-list's output given as data, for faces and face."""
    import subprocess
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-fontfaces")
    import shutil
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    out = []
    singles = []
    for k in range(220):
        fam = rng.choice(FACE_FAMILIES)
        style = rng.choice(FACE_STYLES)
        data = _face_bytes(rng, fam, style[0], style[1], style[2], style[3])
        if rng.random() < 0.35:
            data = _damage_font(rng, data)
        path = os.path.join(folder, f"single{k}.ttf")
        with open(path, "wb") as f:
            f.write(data)
        singles.append(path)
    import struct
    for k, raw in enumerate([b"", b"ttcf", b"ttcf\x00\x01\x00\x00\x00\x00", b"OTTO",
                             b"ttcf" + bytes(8) + struct.pack(">I", 99999), b"\x00\x01\x00\x00\x00\x09"]):
        path = os.path.join(folder, f"edge{k}.ttf")
        with open(path, "wb") as f:
            f.write(raw)
        singles.append(path)
    # (§408: numberOfHMetrics 0, read when an advance is first asked for)
    for k in range(4):
        style = rng.choice(FACE_STYLES)
        data = bytearray(_face_bytes(rng, rng.choice(FACE_FAMILIES), style[0], style[1], style[2], style[3]))
        for i in range(struct.unpack_from(">H", data, 4)[0]):
            tag, _, off, _ = struct.unpack_from(">4sIII", data, 12 + 16 * i)
            if tag == b"hhea":
                data[off + 34:off + 36] = b"\x00\x00"
        path = os.path.join(folder, f"nometrics{k}.ttf")
        with open(path, "wb") as f:
            f.write(bytes(data))
        singles.append(path)
    installed = _installed_fonts()
    for path in singles + installed + [os.path.join(folder, "gone.ttf"), folder]:
        out.append(C("fontfaces.font", path, _font_probes(rng)))
    # families: a folder of faces each
    for k in range(40):
        fam_dir = os.path.join(folder, f"family{k}")
        os.makedirs(fam_dir)
        fam = rng.choice(FACE_FAMILIES)
        paths = []
        for j, style in enumerate(rng.sample(FACE_STYLES, rng.randint(1, 6))):
            f_ = fam if rng.random() < 0.85 else rng.choice(FACE_FAMILIES)
            data = _face_bytes(rng, f_, style[0], style[1], style[2], style[3])
            if rng.random() < 0.1:
                data = _damage_font(rng, data)
            name = f"{fam[:6]}-{style[0].replace(' ', '')}" + rng.choice([".ttf", ".otf", ".TTF", ".ttc", ".ttf"])
            p = os.path.join(fam_dir, name)
            if p in paths:
                continue
            with open(p, "wb") as f:
                f.write(data)
            paths.append(p)
        if rng.random() < 0.3:
            with open(os.path.join(fam_dir, "readme.txt"), "w") as f:
                f.write("x")
        if rng.random() < 0.08:
            # (a collection cut short: not a font, which faces skips; §408)
            with open(os.path.join(fam_dir, "aaa-short.ttc"), "wb") as f:
                f.write(b"ttcf\x00\x01")
        if rng.random() < 0.2:
            os.makedirs(os.path.join(fam_dir, "sub.ttf"))
        elsewhere = os.path.join(folder, f"elsewhere{k}")
        os.makedirs(elsewhere)
        extra = []
        for j in range(rng.randint(0, 3)):
            style = rng.choice(FACE_STYLES)
            p = os.path.join(elsewhere, f"x{j}.ttf")
            with open(p, "wb") as f:
                f.write(_face_bytes(rng, fam, style[0], style[1], style[2], style[3]))
            extra.append(p)
        for _ in range(3):
            listed = extra + rng.sample(paths, min(len(paths), 2)) + rng.sample(singles, 2)
            rng.shuffle(listed)
            fc = rng.choice([None, {"out": _fc_output(rng, listed)}, {"out": _fc_output(rng, listed)},
                             {"error": True}, {"out": ""}])
            out.append(C("fontfaces.faces", rng.choice(paths), fc, rng.random() < 0.5, rng.random() < 0.5))
    # the installed fonts, with what fc-list here says of their family
    fc_list = shutil.which("fc-list")
    for path in installed:
        try:
            from oncemore import fontfaces
            fam = fontfaces.Font(path).family
        except Exception:
            continue
        listed = ""
        if fc_list and fam:
            listed = subprocess.run([fc_list, f":family={fam}", "file"], capture_output=True, text=True,
                                    timeout=20).stdout
        for bold, italic in [(False, False), (True, False), (False, True), (True, True)]:
            out.append(C("fontfaces.faces", path, {"out": listed}, bold, italic))
    out.append(C("fontfaces.faces", os.path.join(folder, "gone.ttf"), None, True, False))
    return out


PSD_NAMES = ["Play", "Background", "", "チャプター", "Bouton 'un'", 'say "hi"', "x" * 300, "Ünïcode", "🎂 cake",
             "</Layer group>", "a\tb", "Buttons"]


def _psd_extra(rng):
    import struct
    from tests import psd_writer
    blocks = [(b"lyid", struct.pack(">I", rng.randint(0, 2 ** 32 - 1))), (b"iOpa", bytes([rng.randint(0, 255)])),
              (b"TySh", psd_writer.TEXT_STUB), (b"SoLd", b"x" * 8), (b"vmsk", bytes(8)), (b"SoCo", bytes(4)),
              (b"vscg", bytes(4)), (b"levl", bytes(2)), (b"lsct", struct.pack(">I", 0)),
              (b"lsct", struct.pack(">I", 7)), (b"lsdk", struct.pack(">I", 2)), (b"iOpa", b""),
              (b"luni", struct.pack(">I", 1000) + "x".encode("utf-16-be")), (b"luni", b"\x00\x00"),
              (b"luni", struct.pack(">I", 3) + "ab\x00".encode("utf-16-be")), (b"lyid", b"\x01"),
              (b"GdFl", bytes(6)), (b"curv", bytes(2)), (b"lsct", struct.pack(">I4s4s", 1, b"8BIM", b"diss")),
              (b"PlLd", bytes(4)), (b"tySh", bytes(2))]
    return rng.sample(blocks, rng.choice([0, 0, 1, 1, 2, 3]))


def _psd_tree(rng, w, h, depth):
    from tests import psd_writer
    nodes = []
    for _ in range(rng.randint(0, 4)):
        name = rng.choice(PSD_NAMES + ["Layer %d" % rng.randint(1, 9)])
        if depth and rng.random() < 0.3:
            nodes.append(psd_writer.Group(name, _psd_tree(rng, w, h, depth - 1), open=rng.random() < 0.5,
                                          visible=rng.random() < 0.8, opacity=rng.choice([255, 128, 0]),
                                          blend=rng.choice([b"pass", b"norm", b"mul "]), extra=_psd_extra(rng)))
            continue
        left, top = rng.randint(-6, w), rng.randint(-6, h)
        right, bottom = left + rng.choice([0, 1, 3, 8, 17, w]), top + rng.choice([0, 1, 4, 9, h])
        lw, lh = max(0, right - left), max(0, bottom - top)
        rgba = psd_writer.pattern(lw, lh, rng.randint(0, 99)) if lw and lh else b""
        mask = None
        if rng.random() < 0.3:
            ml, mt = left + rng.randint(-4, 6), top + rng.randint(-4, 6)
            mw, mh = rng.choice([0, 2, 5, 12]), rng.choice([0, 3, 7])
            mask = {"bounds": (ml, mt, ml + mw, mt + mh),
                    "data": bytes(rng.randrange(256) for _ in range(mw * mh)),
                    "default": rng.choice([0, 255, 128]), "disabled": rng.random() < 0.2}
        nodes.append(psd_writer.Pixel(name, rgba, (left, top, right, bottom), visible=rng.random() < 0.85,
                                      opacity=rng.choice([255, 255, 77]), blend=rng.choice([b"norm", b"scrn"]),
                                      clipping=rng.random() < 0.1, mask=mask, extra=_psd_extra(rng),
                                      compression=rng.choice([None, 0, 1, 2, 3]), alpha=rng.random() < 0.8,
                                      luni=rng.random() < 0.8))
    return nodes


def _psd_resources(rng):
    import struct
    out = b""
    for _ in range(rng.randint(0, 3)):
        kind = rng.choice([1032, 1053, 1005, 1032])
        if kind == 1032:
            guides = [(rng.randint(-100, 3000), rng.choice([0, 1, 2])) for _ in range(rng.randint(0, 4))]
            data = struct.pack(">I8sI", 1, bytes(8), len(guides) + rng.choice([0, 0, 3])) + b"".join(
                struct.pack(">iB", p, k) for p, k in guides)
        elif kind == 1053:
            data = b"".join(struct.pack(">I", rng.choice([0, 1, 7])) for _ in range(rng.randint(0, 3)))
            data += rng.choice([b"", b"\x01"])
        else:
            data = bytes(rng.randint(0, 5))
        name = rng.choice([b"\x00\x00", b"\x03abc", b"\x01x"])
        out += b"8BIM" + struct.pack(">H", kind) + name + struct.pack(">I", len(data)) + data + bytes(len(data) % 2)
    if rng.random() < 0.1:
        out += b"MeSa" + bytes(12)
    return out


def _psd_merged(rng, raw, width, height, depth, gray, psb, merged_alpha, composite):
    """The document with its merged image stored raw or as ZIP (with or
    without prediction) in place of the writer's PackBits."""
    import struct
    import zlib
    from tests import psd_writer
    pos = 26
    pos += 4 + struct.unpack_from(">I", raw, pos)[0]
    pos += 4 + struct.unpack_from(">I", raw, pos)[0]
    sec = struct.unpack_from(">Q" if psb else ">I", raw, pos)[0]
    pos += (8 if psb else 4) + sec
    n = width * height
    flat = composite if composite is not None else bytes(n * 4)
    alpha = flat[3::4]
    planes = []
    for i in range(1 if gray else 3):
        c = flat[i::4]
        if merged_alpha:
            c = bytes((v * a + 255 * (255 - a) + 127) // 255 for v, a in zip(c, alpha))
        planes.append(c)
    if merged_alpha:
        planes.append(alpha)
    planes = [psd_writer.widen(p, depth) for p in planes]
    comp = rng.choice([0, 2, 3, 7])
    if comp == 0:
        body = b"".join(planes)
    elif comp == 2:
        body = zlib.compress(b"".join(planes))
    elif comp == 3:
        body = zlib.compress(b"".join(psd_writer.predict(p, width, height, depth) for p in planes))
    else:
        body = bytes(8)
    return raw[:pos] + struct.pack(">H", comp) + body


def _psd_doc(rng):
    import struct
    from tests import psd_writer
    w, h = rng.randint(1, 32), rng.randint(1, 24)
    depth = rng.choice([8, 8, 8, 16])
    gray = rng.random() < 0.2
    psb = rng.random() < 0.2
    merged_alpha = rng.random() < 0.7
    layers = _psd_tree(rng, w, h, 2)
    composite = psd_writer.pattern(w, h, rng.randint(0, 9)) if rng.random() < 0.7 else None
    globals_ = []
    if rng.random() < 0.1:
        globals_.append((b"Mtrn", bytes(4)))
    if rng.random() < 0.05:
        globals_.append((b"Lr32", bytes(4)))
    if rng.random() < 0.05:
        globals_.append((b"Patt", bytes(3)))
    raw = psd_writer.build_psd(w, h, layers, composite=composite, compression=rng.choice([0, 1, 2, 3]),
                               depth=depth, gray=gray, psb=psb,
                               lr16=rng.choice([None, None, False]) if depth == 16 else None,
                               merged_alpha=merged_alpha, color_mode=rng.choice([None] * 12 + [4, 2, 9]),
                               resources=_psd_resources(rng), global_blocks=globals_)
    if rng.random() < 0.25:
        raw = _psd_merged(rng, raw, w, h, depth, gray, psb, merged_alpha, composite)
    if rng.random() < 0.05:
        raw = raw[:-2] if rng.random() < 0.5 else raw[:rng.randint(26, len(raw))]
    r = rng.random()
    raw = bytearray(raw)
    if r < 0.12:
        raw = raw[:rng.randrange(len(raw) + 1)]
    elif r < 0.22:
        for _ in range(rng.randint(1, 4)):
            raw[rng.randrange(len(raw))] = rng.randrange(256)
    elif r < 0.3:
        field = rng.choice([(4, ">H", [0, 3, 2]), (12, ">H", [0, 57, 2, 1]), (14, ">I", [0, 300001, 2 ** 31]),
                            (18, ">I", [0, 400000]), (22, ">H", [1, 32, 7]), (24, ">H", [0, 4, 8, 1, 3])])
        struct.pack_into(field[1], raw, field[0], rng.choice(field[2]))
    return bytes(raw)


def psd_cases(rng, folder=None):
    """psd (step 5, §406): layered documents made with tests/psd_writer
    (groups in groups, masks inside and outside the layer, every
    compression, 8 and 16 bits, gray, PSB, additional-info blocks of each
    kind, resources with guides and alpha ids, a merged image raw, PackBits
    or ZIP), and damaged copies (cut short, bytes changed, header fields
    out of range); read from a file or from bytes, every layer's pixels,
    mask and tree, the merged image and its PNG."""
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-psd")
    os.makedirs(folder, exist_ok=True)
    out = []
    for k in range(700):
        raw = _psd_doc(rng)
        names = rng.sample(PSD_NAMES, 3) + ["nope"]
        if rng.random() < 0.3:
            path = os.path.join(folder, f"doc{k}.psd")
            with open(path, "wb") as f:
                f.write(raw)
            source = {"path": path}
        else:
            source = {"hex": raw.hex()}
        out.append(C("psd.read", source, names, rng.random() < 0.3))
    for raw in [b"", b"8BPS", b"8BPS\x00\x01", b"8BPX\x00\x01" + bytes(20), b"8BPS\x00\x01" + bytes(6) + bytes(14)]:
        out.append(C("psd.read", {"hex": raw.hex()}, [], False))
    out.append(C("psd.read", {"path": os.path.join(folder, "missing.psd")}, [], False))
    out.append(C("psd.read", {"path": folder}, [], False))
    for w, h in [(1, 1), (3, 2), (0, 0), (5, 0), (2, 2)]:
        for extra in (0, 0, 4, -1):
            n = max(0, w * h * 4 + extra)
            out.append(C("psd.png_bytes", w, h, bytes(rng.randrange(256) for _ in range(n)).hex()))
    # (§408: sizes outside IHDR's 0 to 2**31 - 1, the negative ones passing
    # the length check)
    for w, h, n in [(-1, -1, 4), (-1, -2, 8), (-2, -2, 16), (-1, 0, 0), (0, -1, 0), (2 ** 31, 0, 0),
                    (0, 2 ** 31, 0), (2 ** 31 - 1, 0, 0), (-1, 1, 0)]:
        out.append(C("psd.png_bytes", w, h, bytes(n).hex()))
    return out


SPLIT_LABELS = ["SHOW", "MY_HOLIDAY_DISC_WITH_A_VERY_LONG_NAME_X", "運動会 2026", "", None, "  pad  ",
                "ÉTÉ_ÉTÉ_ÉTÉ_ÉTÉ_ÉTÉ_ÉTÉ_ÉTÉ_ÉT", 7]


def _split_action(rng, tids, mids, pids):
    tid = rng.choice(tids + ["gone"])
    return rng.choice([
        f"title:{tid}", f"chapter:{tid}:{rng.randint(1, 6)}", f"menu:{rng.choice(mids + ['gone'])}",
        f"menu:{rng.choice(mids + ['x'])}:b1", f"menu:chapters_{tid}", f"menu:chapters_{tid}_2",
        f"menu:chapters_{tid}~2", f"playlist:{rng.choice(pids + ['gone'])}", "playall", "stop",
        "resume", "lastmenu", "audio:2", "subtitle:off", f"menu:continued{rng.choice(['', 'X', '_2'])}",
        "title:" + tid, "title:" + tid])


def _split_valid_action(rng, tids, mids, pids, first=False):
    """An action the project check takes (to a title, chapter, menu or
    playlist that is there, now and then one that is not)."""
    tid = rng.choice(tids) if tids else "gone"
    choices = [f"title:{tid}", f"menu:{rng.choice(mids)}" if mids else f"title:{tid}", "playall",
               f"playlist:{rng.choice(pids)}" if pids else f"title:{tid}"]
    if not first:
        choices += [f"chapter:{tid}:{rng.randint(1, 3)}", f"title:{tid}", "stop"]
        if mids:
            choices.append(f"menu:{rng.choice(mids)}:b0")
    return rng.choice(choices)


def _split_project(rng, valid=False):
    """A made-up DVD project for the cut (tests/test_split_disc's kind);
    `valid`: one the project check takes, but now and then."""
    n = rng.choice([0, 1, 1, 2, 3, 4, 5, 6])
    tids = [rng.choice(["a", "b", "c", "d", "m", "t"]) + str(i) for i in range(n)]
    mids = ["main", "extras", "continued", "continued_2", "chapters_x"][:rng.randint(0, 5)]
    pids = ["p1", "p2"][:rng.randint(0, 2)]
    act = _split_valid_action if valid else _split_action
    titles = []
    seconds = {}
    generated = {}
    for tid in tids:
        t = {"id": tid}
        kind = rng.random()
        if kind < 0.75:
            t["source"] = f"media/{tid}.mp4"
        elif kind < 0.85:
            t["clips"] = [{"source": "media/x.mp4"}]
        elif kind < 0.92:
            t["slideshow"] = {"slides": []}
        length = rng.choice([10, 60, 100, 600, 1200, 2000, 3600.5])
        seconds[tid] = length
        if rng.random() < 0.8:
            ch = sorted(rng.sample(range(0, int(length) + 200, 10), rng.randint(1, 6)))
            t["chapters"] = [rng.choice([c, {"time": c, "name": f"C{c}"}, f"00:{c // 60:02d}:{c % 60:02d}",
                                         float(c) + 0.5]) for c in ch]
            if rng.random() < 0.05:
                t["chapters"].append(rng.choice(["bad", {"name": "no time"}, None]))
        if rng.random() < 0.3:
            t["in"] = rng.choice([0, 5, 100, "00:00:20"])
        if rng.random() < 0.2:
            t["out"] = rng.choice([length, length - 30, 500, None])
        if rng.random() < 0.15:
            t[rng.choice(["buttons", "audio_tracks", "angles", "picture"])] = []
        if rng.random() < 0.1:
            t["audio"] = rng.choice([{"passthrough": True}, {"codec": "dts"}, {"codec": "ac3"}])
        if rng.random() < 0.05:
            t["transcode"] = False
        if rng.random() < 0.4:
            t["end_action"] = act(rng, tids, mids, pids)
        if rng.random() < 0.2:
            t["remote_menu"] = rng.choice(mids + ["gone", f"chapters_{tid}"])
        if rng.random() < 0.35:
            t["auto_chapter_menu"] = rng.choice([True, {"id": f"ch_{tid}"}, {"back": "menu:main"},
                                                 {"id": None, "back": act(rng, tids, mids, pids)},
                                                 {}, False])
            base = (t["auto_chapter_menu"].get("id") if isinstance(t["auto_chapter_menu"], dict)
                    else None) or f"chapters_{tid}"
            if rng.random() < 0.7:
                generated[tid] = [base] + [f"{base}_{k}" for k in range(2, rng.randint(2, 4))]
        if rng.random() < 0.1 and "source" in t and "buttons" not in t:
            t["buttons"] = [{"id": "tb", "action": act(rng, tids, mids, pids)}]
        titles.append(t)
    menus = []
    for mid in mids:
        m = {"id": mid, "buttons": []}
        for k in range(rng.randint(0, 4)):
            b = {"id": f"b{k}", "label": f"B{k}", "x": 100, "y": 100,
                 "action": act(rng, tids, mids, pids)}
            if rng.random() < 0.3:
                b["thumbnail"] = rng.choice([{"x": 0, "y": 0}, {"time": 30}, {"time": None}])
            if rng.random() < 0.2:
                b["override"] = act(rng, tids, mids, pids)
            if rng.random() < 0.1:
                b["audio"] = 2
            if rng.random() < 0.1:
                b["subtitle"] = 1
            m["buttons"].append(b)
        if rng.random() < 0.2:
            m["end_action"] = act(rng, tids, mids, pids)
        if rng.random() < 0.2:
            m["return_to"] = rng.choice(mids + ["gone", "chapters_" + (tids[0] if tids else "x")])
        menus.append(m)
    disc = {"label": rng.choice(SPLIT_LABELS), "standard": rng.choice(["NTSC", "PAL"]),
            "aspect": "16:9", "target": "DVD5"}
    if rng.random() < 0.5:
        disc["first_play"] = act(rng, tids, mids, pids)
    if rng.random() < 0.2:
        disc["title_key"] = act(rng, tids, mids, pids)
    if rng.random() < 0.15:
        disc["layer_break"] = rng.choice(["auto", f"{(tids or ['x'])[0]}:2", "gone:1"])
    if rng.random() < 0.15:
        disc["theme"] = rng.choice([{"background_color": "#112233"}, {}])
    if rng.random() < 0.04:
        disc["format"] = rng.choice(["bluray", "dvd"])
    data = {"version": 1, "disc": disc, "titles": titles, "menus": menus}
    if rng.random() < 0.15:
        del data["menus"]
    if pids:
        data["playlists"] = [{"id": pid, "items": rng.sample(tids, min(len(tids), rng.randint(0, 3))),
                              **({"end_action": act(rng, tids, mids, pids)} if rng.random() < 0.4
                                 else {})} for pid in pids]
    if rng.random() < 0.03:
        data["scripts"] = [{"id": "s"}]
    if rng.random() < 0.03 and seconds:
        seconds.pop(rng.choice(list(seconds)))
    return data, seconds, generated


def _split_tree(rng, k):
    """A project folder on disk for split(): (files, rel, inspect spec)."""
    data, seconds, _ = _split_project(rng, valid=True)
    mids = [m["id"] for m in data.get("menus") or []]
    tids = [t["id"] for t in data["titles"]]
    clean = rng.random() < 0.85
    for t in data["titles"]:
        t.pop("clips", None), t.pop("slideshow", None), t.pop("picture", None), t.pop("angles", None)
        t.pop("audio_tracks", None), t.pop("buttons", None)
        t.setdefault("source", f"media/{t['id']}.mp4")
        if isinstance(t.get("auto_chapter_menu"), dict) and t["auto_chapter_menu"].get("id") is None:
            t["auto_chapter_menu"].pop("id", None)
        if clean:
            t["chapters"] = [c for c in t.get("chapters") or [0]
                             if isinstance(c, (int, float, str)) and c != "bad" or isinstance(c, dict) and "time" in c]
            if t.get("out", 0) is None:
                t.pop("out")
            if t.get("remote_menu") not in mids:
                t.pop("remote_menu", None)
            if rng.random() < 0.7:
                t.pop("transcode", None), t.pop("audio", None)
    if clean:
        dd = data["disc"]
        if not isinstance(dd.get("label"), str) or not dd["label"].strip():
            dd["label"] = "SHOW"
        for k in ("first_play", "title_key"):
            if k in dd and dd[k].split(":")[0] not in ("menu", "title", "playall", "playlist"):
                dd.pop(k)
            elif k in dd and dd[k].count(":") > 1 and dd[k].startswith("menu:"):
                dd[k] = dd[k].rsplit(":", 1)[0]
        if dd.get("layer_break") not in (None, "auto"):
            dd.pop("layer_break")
        for m in data.get("menus") or []:
            if not m["buttons"]:
                m["buttons"].append({"id": "b0", "label": "B0", "x": 100, "y": 100,
                                     "action": f"title:{tids[0]}" if tids else "stop"})
            for b in m["buttons"]:
                pointed = b["action"].split(":")[0] in ("title", "chapter")
                if not pointed or rng.random() < 0.5:
                    b.pop("thumbnail", None), b.pop("override", None)
                b.pop("audio", None), b.pop("subtitle", None)
                if "thumbnail" in b:
                    b["thumbnail"] = dict(b["thumbnail"], x=0, y=0, w=80, h=45)
                    if b["thumbnail"].get("time", 0) is None:
                        b["thumbnail"].pop("time")
            if m.get("return_to") not in mids:
                m.pop("return_to", None)
        for pl in data.get("playlists") or []:
            if not pl["items"] and tids:
                pl["items"] = [tids[-1]]
        if not tids:
            data["titles"].append({"id": "t9", "source": "media/t9.mp4"})
            seconds["t9"] = 600
    files = {}
    for t in data["titles"]:
        if rng.random() < 0.95:
            files["show/" + t["source"]] = "x"
    if rng.random() < 0.2 and data["titles"]:
        data["titles"][0]["source"] = rng.choice(["../shared/a.mp4"] * 4 + ["~/nope.mp4", "/abs/a.mp4"])
        files["shared/a.mp4"] = "x"
    rel = "show/project.oncemore.json"
    text = json.dumps(data, ensure_ascii=False, indent=rng.choice([None, 2]))
    r = rng.random()
    if r < 0.03:
        text = text[:-3]
    elif r < 0.05:
        text = "[]"
    if rng.random() > 0.02:
        files[rel] = text
    if rng.random() < 0.08:
        files[f"show-disc{rng.choice([1, 2])}/x"] = "x"
    if rng.random() < 0.1:
        rel = "show"
    durations = {t["id"]: seconds.get(t["id"], rng.choice([10, 60, 600])) for t in data["titles"]}
    rate = rng.choice([1000, 300000, 1200000])
    total = sum(durations.values())
    spec = {"durations": durations, "rate": rate,
            "capacity": int(total * rate * rng.choice([0.3, 0.55, 0.7, 0.9, 1.1, 3]))}
    if rng.random() < 0.08 and data["titles"]:
        spec["broken"] = [rng.choice(data["titles"])["id"]]
    return files, rel, spec


def splitdisc_cases(rng, folder=None):
    """splitdisc (step 5, §406): the cut and the two halves on made-up DVD
    projects (titles to cut at a chapter or not, chapter menus with pages,
    playlists, links of every kind to the other disc, notice ids taken,
    labels long and not ASCII, Blu-ray, scripts, titles without a
    recording, a title without a length), with a made-up fits test; the
    paths a project reads and their rebase; and split() on project folders
    written to disk with build.inspect made up from the case (too full,
    fits, low, broken, folders already there, bad JSON, no project)."""
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-split")
    out = []
    projects = [c["data"] for c in json.load(open(os.path.join(os.path.dirname(__file__),
                                                                 "rust_parity_projects.json")))
                if isinstance(c.get("data"), dict)
                and (c["data"].get("disc") or {}).get("format", "dvd") == "dvd"]
    for _ in range(500):
        if projects and rng.random() < 0.2:
            data = copy.deepcopy(rng.choice(projects))
            try:
                seconds = {t["id"]: rng.choice([30, 600, 2400]) for t in data["titles"]}
            except (KeyError, TypeError):
                continue
            generated = {}
        else:
            data, seconds, generated = _split_project(rng)
        sum_ = FLOAT_SUM
        out.append(C("splitdisc.cuts", data, seconds, sum_))
        total = sum(seconds.values())
        spec = {"cap": rng.choice([0, total / 2, total * 0.6, total, total / 3 + 1])}
        if rng.random() < 0.1 and data.get("titles"):
            spec["bad"] = [rng.choice(data["titles"]).get("id")]
        texts = rng.choice([None, None, {"next": "Disc 2 に続きます", "back": "戻る"}, {"prev": "x"}])
        defaults = rng.choice([None, {}, {"back": "menu:main"}, {"back": "menu:gone"}])
        out.append(C("splitdisc.plan", data, seconds, generated, spec, texts, defaults, sum_))
    for _ in range(200):
        # (titles that can be cut at a chapter, one too long for a disc)
        data, seconds, generated = _split_project(rng, valid=True)
        for t in data["titles"]:
            for key in ("clips", "slideshow", "picture", "angles", "audio_tracks", "buttons", "transcode"):
                t.pop(key, None)
            t.setdefault("source", f"media/{t['id']}.mp4")
            t["chapters"] = [c for c in t.get("chapters") or [0] if c not in ("bad", None)
                             and not (isinstance(c, dict) and "time" not in c)]
            if rng.random() < 0.7:
                t.pop("audio", None)
        data.pop("scripts", None)
        data["disc"].pop("format", None)
        seconds = {t["id"]: seconds.get(t["id"], 600) for t in data["titles"]}
        top = max(seconds.values(), default=0)
        spec = {"cap": top * rng.choice([0.5, 0.6, 0.8, 0.95, 1.0])}
        out.append(C("splitdisc.cuts", data, seconds, None))
        out.append(C("splitdisc.plan", data, seconds, generated, spec, None,
                     rng.choice([None, {"back": "menu:main"}]), FLOAT_SUM))
    # (§408: a menu of one's own whose id starts with the notice's)
    for own in ["continuedX", "continued_2", "continue", "main"]:
        for start in [f"menu:{own}", "title:b", "menu:main"]:
            data = {"version": 1,
                    "disc": {"label": "SHOW", "standard": "NTSC", "aspect": "16:9", "target": "DVD5",
                             "first_play": start, "title_key": start},
                    "titles": [{"id": "a", "source": "media/a.mp4"}, {"id": "b", "source": "media/b.mp4"}],
                    "menus": [{"id": "main", "buttons": [
                                  {"id": "pa", "label": "pa", "x": 100, "y": 100, "action": "title:a"},
                                  {"id": "pb", "label": "pb", "x": 100, "y": 200, "action": "title:b"},
                                  {"id": "po", "label": "po", "x": 100, "y": 300, "action": f"menu:{own}"}]},
                              {"id": own, "buttons": [{"id": "go", "label": "go", "x": 100, "y": 100,
                                                       "action": "menu:main"}]}]}
            if own == "main":
                data["menus"].pop()
            for cap in [100, 150, 250]:
                out.append(C("splitdisc.plan", data, {"a": 100, "b": 100}, {}, {"cap": cap}, None, None,
                             FLOAT_SUM))
    for _ in range(60):
        data, _, _ = _split_project(rng)
        paths = [t["source"] for t in data["titles"] if "source" in t][:rng.randint(0, 3)]
        out.append(C("splitdisc.rebase", data, paths, rng.choice(["/p/show", "/p/a b"]),
                     rng.choice(["/p/show-disc1", "/q", "/p/show/sub"])))
    for k in range(60):
        files, rel, _ = _split_tree(rng, k)
        try:
            data = json.loads(files.get("show/project.oncemore.json", "{}"))
        except ValueError:
            continue
        if not isinstance(data, dict) or "disc" not in data:
            continue
        # (split reads the paths of a project the check took: a label as text)
        if not isinstance(data["disc"].get("label"), str):
            data["disc"]["label"] = "SHOW"
            files["show/project.oncemore.json"] = json.dumps(data)
        out.append(C("splitdisc.paths", data, "show/project.oncemore.json",
                     os.path.join(folder, f"paths{k}-{{impl}}"), files))
    for k in range(300):
        files, rel, spec = _split_tree(rng, k)
        into = rng.choice([None, None, "out", "show", "show/../out2"])
        texts = rng.choice([None, {"next": "続き"}])
        out.append(C("splitdisc.split", os.path.join(folder, f"split{k}-{{impl}}"), files, rel, into, texts,
                     rng.random() < 0.3, spec, sys.version_info[1]))
    out.append(C("splitdisc.split", os.path.join(folder, "none-{impl}"), {}, "show", None, None, False, {}, sys.version_info[1]))
    return out


# -- step 6 (DECISIONS §409) ------------------------------------------------------------
#
# The modules that are mostly computation: what they work out on their own,
# and, where they run a program or a vendored library's writer, what they
# do with the answer the case gives (ffmpeg's output, a probe's durations,
# an ISO tool writing its file or not). The projects are the build's own
# cases (§398), a sample of each set, with RICH's variants.

def _folder(name, folder):
    import tempfile
    folder = folder or os.path.join(tempfile.gettempdir(), f"oncemore-parity-{name}")
    os.makedirs(folder, exist_ok=True)
    return folder


_BUILT = []


def _projects(rng, n, keys=()):
    """A sample of the build's projects (with their facts), those whose text
    names one of `keys` first, and RICH's variants."""
    if not _BUILT:
        _BUILT.extend(c["args"] for c in build_cases(random.Random("build-393")) if c["fn"] == "project.build")
    pool = [a for a in _BUILT if not keys or any(k in json.dumps(a[0]) for k in keys)]
    out = [list(a) for a in rng.sample(pool, min(n, len(pool)))]
    out += [[v, _facts()] for v in _variants()]
    out += [[b, _facts()] for b in (RICH, TIGHT, SMALL, BLURAY)]
    return out


REPORT_TEXTS = ["Encoding title t1", "", "日本語のメッセージ", "a\nb", 'quote "x"', None, 7, 1.5, ["a"],
                {"k": 1}, "\u2028", "tab\there", "\x00"]


def _report_ops(rng):
    ops, now = [], 0.0
    steps = ["encode", "iso", "burn", "", "slideshow"]
    items = [None, "t1", "m2", "", 0, "日本"]
    for _ in range(rng.randint(0, 14)):
        r = rng.random()
        if r < 0.1:
            ops.append(["info", rng.choice(REPORT_TEXTS)])
        elif r < 0.17:
            ops.append(["debug", rng.choice(REPORT_TEXTS)])
        elif r < 0.25:
            ops.append(["warn", rng.choice(REPORT_TEXTS)])
        elif r < 0.33:
            ops.append(["step", rng.choice(steps), rng.choice(REPORT_TEXTS), rng.choice(items)])
        elif r < 0.4:
            ops.append(["work", rng.choice(steps), rng.choice([
                {}, {"t1": 12.5, "t2": 3}, {"a": "7.25", "b": True}, {"x": "nope"}, {"x": None},
                {"t1": 1e300 * 10}, {"t1": 0.0005, "t2": 2.0005, "t3": -1.2345}, {"ü": "1_000"}])])
        elif r < 0.8:
            now += rng.choice([0.0, 0.1, 0.25, 0.3, 1.0, 0.249999, -0.5])
            ops.append(["progress", now, rng.choice(steps[:2]), rng.choice(
                [0.0, 0.1, 0.5, 0.5, 0.99999, 1.0, 1.5, -0.2, 0.123456789, float("nan"), 1, 0, 2, 0.5 + 1e-10]),
                rng.choice(items[:3]), rng.choice([None, None, {"speed": "4x"}, {}, "buffers 90%"])])
        elif r < 0.88:
            ops.append(["result", rng.choice([{}, {"path": "/x/out.iso", "bytes": 12}, {"ok": False, "event": "x"},
                                              None]), rng.choice([None, "Done.", "", 5])])
        else:
            extra = rng.choice([{}, {"issues": [{"path": "titles[0]", "message": "no source"},
                                                {"path": "", "message": "general"}, {"message": "plain"}]},
                                {"output": "ffmpeg said\nthis", "log": "/tmp/log.txt", "code": "x"},
                                {"output": "", "log": None}, {"issues": [{"path": "p"}]},
                                {"issues": [{"path": "a", "message": "b"}], "details": {"k": [1]}}])
            ops.append(["error", rng.choice(REPORT_TEXTS), rng.choice([None, "", "Try again.", 3]), extra])
    return ops


def report_cases(rng):
    out = []
    for _ in range(500):
        out.append(C("report.reporter", rng.random() < 0.5, rng.random() < 0.5, rng.random() < 0.5,
                     _report_ops(rng)))
    for _ in range(250):
        ops, now = [], rng.choice([0.0, 100.0, 5.5])
        for _ in range(rng.randint(0, 25)):
            now += rng.choice([0.0, 0.5, 1.0, 3.0, 10.0, 20.0, 25.0, -1.0, 0.001])
            if rng.random() < 0.7:
                ops.append(["update", now, rng.choice([0.0, 0.01, 0.04, 0.05, 0.1, 0.3, 0.5, 0.75, 0.999, 1.0,
                                                       1.2, -0.1, rng.random(), float("nan")])])
            else:
                ops.append(["remaining", now])
        out.append(C("report.eta", ops))
    return out


SCENE_VALUES = [None, 0.3, "0.3", " 0.25 ", "1e-1", "nan", "inf", "-inf", 0.05, 0.95, 0.0499999, 0.95000001,
                1, 0, True, False, "abc", [], {}, 10 ** 400, "١", "0_5", "", 2, -0.5, 1.0, 1e-300, "10", 10, 0.999]


def _showinfo(rng, n):
    lines = ["ffmpeg version x", "Input #0, mov,mp4", "  Stream #0:0: Video: h264"]
    t = 0.0
    for _ in range(n):
        t += rng.choice([0.04, 0.5, 1.0, 3.3, 9.99, 10.0, 12.5, 30.0, 0.0])
        form = rng.random()
        num = rng.choice([f"{t:.6f}", f"{t:g}", str(int(t)), f"{t:.1f}", f"{t}."])
        if form < 0.7:
            lines.append(f"[Parsed_showinfo_2 @ 0x55] n:{rng.randint(0, 99)} pts:{int(t * 90000)} "
                         f"pts_time:{rng.choice(['', ' ', '  ', chr(9), chr(12)])}{num} duration:1")
        elif form < 0.8:
            lines.append(f"[Parsed_showinfo_2 @ 0x55] config in time_base: 1/90000")
        elif form < 0.88:
            lines.append(f"[other] pts_time:{num}")
        elif form < 0.94:
            lines.append(f"[Parsed_showinfo_2] pts_time:-{num}")
        else:
            lines.append(f"[Parsed_showinfo_2] pts_time:\u3000{num}")
    sep = rng.choice(["\n", "\r\n", "\r", "\x85", "\u2028", "\n\n"])
    return sep.join(lines) + rng.choice(["", "\n", "  \n"])


def soundlevels_cases(rng):
    out = [C("soundlevels.command", p, n) for p in ["a.mp4", "ビデオ.mov", "-x.mp4"] for n in (0, 3)]
    summary = ("[Parsed_ebur128_0 @ 0x1] Summary:\n\n  Integrated loudness:\n    I:         {} LUFS\n    Threshold: -31.1 LUFS\n\n"
               "  Loudness range:\n    LRA:        {} LU\n    Threshold: -41.1 LUFS\n    LRA low:   -41.1 LUFS\n"
               "    LRA high:  -21.1 LUFS\n\n  True peak:\n    Peak:      {} dBFS\n")
    values = ["-21.1", "0.0", "-70.0", "-69.9", "20.0", "-inf", "inf", "nan", "x", "-3.1", "1e7", "+1.2", "1_0", ""]
    for _ in range(300):
        text = summary.format(*(rng.choice(values) for _ in range(3)))
        out.append(C("soundlevels.read", rng.choice([text, text + text, "I: -3 LUFS\n" + text, text.replace("\n", "\r\n"),
                                                     text.replace("    ", "\t"), text[:rng.randint(0, len(text))],
                                                     text.replace(" LUFS", "LUFS"), text.replace("Peak", " Peak")])))
    return out


def scenes_cases(rng):
    out = []
    for s in ["low", "medium", "high", "Medium", "", 5, None, [], {}, "x" * 3, 0.5]:
        for t in [None, 0.3, "0.6"]:
            for g in [10.0, 1, "2.5"]:
                out.append(C("scenes.settings", s, t, g))
    # (§411: names that are not strings, numbers too large for a float)
    for s in [["low"], {"low": 1}, [[]], 10 ** 400]:
        out.append(C("scenes.settings", s, None, 10.0))
    for t, g in [(10 ** 400, 10.0), (0.3, 10 ** 400), (-(10 ** 400), 1), (0.3, -(10 ** 400))]:
        out.append(C("scenes.settings", "medium", t, g))
    for _ in range(300):
        out.append(C("scenes.settings", rng.choice(["low", "medium", "high", "huge"]), rng.choice(SCENE_VALUES),
                     rng.choice(SCENE_VALUES + [10.0, 1.0, 0.9999, "inf", 3600])))
    for _ in range(400):
        out.append(C("scenes.detect", rng.choice(["/m/a.mp4", "ビデオ.mov", "a b.mkv", "-x.mp4"]),
                     rng.choice([0.35, 0.2, 0.5, 0.0001, 0.12345, 1, 0, 1.5, -0.1, float("nan"), 0.9995]),
                     rng.choice([10.0, 1.0, 0.0, 5, 30.0, float("nan"), 3.3]),
                     rng.choice([0.0, 0, 5.0, 12.3456, 7, -2.0, 0.0004]),
                     rng.choice([None, None, 60.0, 30, 3.0, 1000.0, -5.0]),
                     rng.choice([0, 0, 0, 0, 1, -9, 255]), _showinfo(rng, rng.randint(0, 30))))
    out.append(C("scenes.detect", "a.mp4", 0.3, 10.0, 0.0, None, 1, ""))
    out.append(C("scenes.detect", "a.mp4", 0.3, 10.0, 0.0, None, 1, "\n".join(f"line {i}" for i in range(40))))
    return out


AVCHD_NAMES = ["index.bdmv", "MovieObject.bdmv", "00000.mpls", "00001.clpi", "00002.m2ts", "00003.M2TS",
               "abc.Mpls", "x.clpi.m2ts", "ß.m2ts", "ǆ.clpi", "noext", ".mpls", "a.b.c.mpls", "index.BDMV",
               "x.txt", "ﬁle.m2ts", "日本.mpls", "a.m2ts ", "İ.clpi"]


def avchd_cases(rng, folder=None):
    folder = _folder("avchd", folder)
    out = []
    for data, facts in _projects(rng, 500, ("titles",)):
        copied = {}
        for t in (data.get("titles") or []) if isinstance(data, dict) else []:
            if isinstance(t, dict) and isinstance(t.get("id"), str) and rng.random() < 0.5:
                copied[t["id"]] = rng.choice([1_000_000, 15_000_000, 21_000_000, 21_408_000, 40_000_000, 2.5e7])
        out.append(C("avchd.built", data, facts, copied))
    for name in AVCHD_NAMES:
        out.append(C("avchd.name_of", name))
    for k in range(40):
        files = {}
        for sub in ("", "BACKUP/"):
            if rng.random() < 0.85:
                for name in rng.sample(["index.bdmv", "MovieObject.bdmv"], rng.randint(0, 2)):
                    files[f"BDMV/{sub}{name}"] = rng.choice(["x", "data" * 10, ""])
            for fold, ext in (("PLAYLIST", "mpls"), ("CLIPINF", "clpi"), ("STREAM", "m2ts")):
                r = rng.random()
                if r < 0.1:
                    continue
                if r < 0.15:
                    files[f"BDMV/{sub}{fold}"] = "a file, not a folder"
                    continue
                for n in range(rng.randint(0, 3)):
                    name = rng.choice([f"{n:05d}.{ext}", f"{n:05d}.{ext.upper()}", f"{n:05d}.txt", "x.jpg"])
                    files[f"BDMV/{sub}{fold}/{name}"] = "clip" * rng.randint(0, 5)
                if ext == "m2ts" and k in (3, 17):
                    files[f"BDMV/{sub}{fold}/00099.m2ts"] = {"size": 4 * 2 ** 30 + rng.choice([-1, 0, 5])}
        if rng.random() < 0.3:
            files["out/PRIVATE/AVCHD/BDMV/old.txt"] = "old"
        out.append(C("avchd.lay_out", os.path.join(folder, f"lay{k}-{{impl}}"), files, "BDMV",
                     rng.choice(["out", "out/sub", "."])))
    return out


def isomake_cases(rng, folder=None):
    folder = _folder("isomake", folder)
    out = []
    for name in ["hdiutil", "genisoimage", "mkisofs", "xorriso", "builtin", "auto", "", "HDIUTIL"]:
        for label in ["DISC", "運動会", "", "a b"]:
            out.append(C("iso.command", name, f"/usr/bin/{name}", "/s/DVD", "/o/x.iso", label))
    for k in range(30):
        files = {}
        for e in rng.sample(["VIDEO_TS/VIDEO_TS.IFO", "AUDIO_TS", "EXTRA/readme.txt", ".work/x", ".DS_Store",
                             "VIDEO_TS/VTS_01_1.VOB", "Ω/f.txt", "zz", "AUDIO_TS/a"], rng.randint(0, 6)):
            files["DVD/" + e] = None if "." not in e.split("/")[-1] and e != "zz" else "data"
        if rng.random() < 0.3:
            files["DVD.iso-staging/old"] = "x"
        out.append(C("iso.entries", os.path.join(folder, f"entries{k}-{{impl}}"), files))
    tools = [["builtin", None], ["hdiutil", "/usr/bin/hdiutil"], ["genisoimage", "/usr/bin/genisoimage"],
             ["mkisofs", "/opt/mkisofs"], ["xorriso", "/usr/bin/xorriso"], ["odd", "/x/odd"]]
    for k in range(160):
        files = {"DVD/VIDEO_TS/VIDEO_TS.IFO": "ifo", "DVD/VIDEO_TS/VTS_01_1.VOB": "vob" * 5}
        if rng.random() < 0.1:
            files = {"DVD/AUDIO_TS": None}
        for e in rng.sample(["DVD/.work/log.txt", "DVD/EXTRA/a.txt", "DVD/AUDIO_TS", "DVD/notes.pdf",
                             "out/disc.iso", "DVD.iso-staging/stale"], rng.randint(0, 3)):
            files[e] = None if e.endswith("AUDIO_TS") else "x"
        tool = rng.choice(tools)
        names = {"udf_volume": rng.choice(["DISC", "OTHER", None, ""]), "iso_volume": "DISC"}
        out.append(C("iso.make", os.path.join(folder, f"make{k}-{{impl}}"), files, tool,
                     rng.choice(["plain", "plain", "plain", "iso", "cdr", None, "fail"]), names,
                     rng.choice(["DISC", "運動会", ""]), rng.choice([None, None, "運動会 2026", ""]),
                     rng.choice([0, 0, 32]), rng.random() < 0.6))
    return out


def clips_cases(rng, folder=None):
    folder = _folder("clips", folder)
    media = os.path.join(folder, "media")
    os.makedirs(media, exist_ok=True)
    for name, size in (("c1.mp4", 1000), ("still.jpg", 50), ("c2.mov", 7), ("a.mp4", 3)):
        with open(os.path.join(media, name), "wb") as f:
            f.write(b"x" * size)
        os.utime(os.path.join(media, name), ns=(1_700_000_000_123_456_789, 1_700_000_000_123_456_789))
    out = []
    projects = _projects(rng, 260, ("clips", "thumbnail"))
    for k, (data, facts) in enumerate(projects):
        answers = {}
        for t in (data.get("titles") or []) if isinstance(data, dict) else []:
            for c in (t.get("clips") or []) if isinstance(t, dict) else []:
                if isinstance(c, dict) and isinstance(c.get("source"), str):
                    src = "/p/" + c["source"] if not c["source"].startswith("/") else c["source"]
                    answers[src] = rng.choice([{"duration": rng.choice([5.0, 20.0, 61.234, 3, 0.04, 0])}, {},
                                               {"duration": None}, "error", {"duration": 1e6}])
            if isinstance(t, dict) and isinstance(t.get("source"), str):
                answers["/p/" + t["source"]] = rng.choice([{"duration": 300.5}, {}, "error", {"duration": 12}])
        answers["/home/u/Movies/only.mp4"] = {"duration": 1250.0}
        modes = {"t2": "pulldown"} if rng.random() < 0.2 else {}
        which = ["resolve", "apply", "apply_all", "thumbnail_times"][k % 4]
        out.append(C("clips.apply", data, facts, modes, answers, which))
        if k % 3 == 0:
            f = dict(facts, path=os.path.join(folder, "project.oncemore.json"))
            out.append(C("clips.keys", data, f, modes, rng.choice(["/cache", "/c/x y", folder])))
    for info in [{"fps": "30000/1001"}, {"fps": "25/1"}, {"fps": "1/0"}, {"fps": "a/b"}, {"fps": "30/1/2"},
                 {"fps": " 24 / 1 "}, {"fps": "２４/1"}, {"fps": "1_000/1"}, {"fps": 29.97}, {"fps": 30},
                 {"fps": "29.97"}, {"fps": "nan"}, {"fps": True}, {"fps": 0}, {"fps": ""}, {"fps": None}, {},
                 {"fps": [1]}, {"fps": "inf"}, {"fps": 23.9760239}, {"fps": "-30/1"}, {"fps": "0/1"},
                 {"fps": 1e308}, {"fps": "1e400"}]:
        out.append(C("clips.rate", info))
    infos = [{"has_video": True, "width": 1920, "height": 1080, "fps": "30000/1001", "has_audio": True},
             {"has_video": True, "width": 1280, "height": 720, "fps": "30000/1001", "audio_streams": [1]},
             {"has_video": True, "width": 1920, "height": 1080, "fps": "25/1"},
             {"has_video": False, "has_audio": True}, {}, {"has_video": True, "fps": "nan"},
             {"has_video": True, "width": 1920.0, "height": 1080, "fps": 29.97, "has_audio": True}, "error"]
    for k in range(120):
        n = rng.choice([0, 1, 2, 2, 3, 5])
        paths = [rng.choice(["/a.mp4", "/b.mov", "/c.mkv", "/d.mp4", "/e.jpg"]) for _ in range(n)]
        answers = {p: rng.choice(infos) for p in set(paths)}
        out.append(C("clips.join_check", paths if k % 17 else "not a list", answers))
    return out


SHOW_IMAGES = ["/m/a.jpg", "/m/b.png", "/m/c.gif", "/m/D.GIF", "/m/e f.jpg", "/m/写真.jpg"]


def _slideshow_spec(rng, n=None):
    n = rng.choice([1, 2, 3, 4, 7]) if n is None else n
    slides = []
    for _ in range(n):
        s = {"image": rng.choice(SHOW_IMAGES), "duration": rng.choice([5.0, 3, 0.5, 1.25, 7.333, 2.0, 0.04])}
        if rng.random() < 0.2:
            s["fit"] = rng.choice(["fit", "fill"])
        if rng.random() < 0.3:
            s["transition"] = rng.choice(["none", "random", "wipeleft", "dissolve", "cut", "slideup"])
        if rng.random() < 0.3:
            s["pan_zoom"] = rng.choice([False, True, {"amount": 0.2}, {"direction": "in"},
                                        {"amount": 0.125, "direction": "out"}, {}])
        slides.append(s)
    return {"slides": slides, "transition": rng.choice(["crossfade", "random", "none", "fadeblack", "radial"]),
            "transition_duration": rng.choice([1.0, 0.5, 2, 0.0, 1.3333]),
            "pan_zoom": rng.choice([False, False, True, {"amount": 0.15}, {"direction": "alternate"},
                                    {"amount": 0.05, "direction": "in"}, {"amount": 1}]),
            "audio_fade": rng.choice([2.0, 0.0, 5, 1.5]),
            "audio": rng.choice([None, "/m/song.mp3", ["/m/a.mp3", "/m/b.m4a"], [], "", ["/m/one.mp3"]]),
            "background_color": rng.choice(["#000000", "#ffcc00", "#12345678", "abcdef"]),
            "fit": rng.choice(["fit", "fill"]), "music_length": rng.choice([None, 10.0, 3.0, 0.0])}


def slideshow_cases(rng, folder=None):
    folder = _folder("slideshow", folder)
    out = []
    for k in range(500):
        d = _slideshow_spec(rng, 0 if k % 97 == 0 else None)
        n = len(d["slides"])
        ks = [0, 1, n - 1, -1, n] if n else [0]
        part = None
        if n > 1 and rng.random() < 0.5:
            a = rng.randrange(n)
            part = [a, rng.randint(a + 1, n)]
        out.append(C("slideshow.show", d, rng.choice(["NTSC", "PAL"]), rng.choice(["16:9", "4:3"]), ks,
                     [1, 25, 150], part, rng.choice([0, 3, 7]),
                     rng.choice([60.0, 10.0, 0.0, -1.0, 1.0, 30, 0.7]), FLOAT_SUM))
    for k in range(3):
        d = _slideshow_spec(rng, rng.choice([61, 125]))
        out.append(C("slideshow.show", d, "NTSC", "16:9", [0, 60], [100], [0, 60], 0, 600.0, FLOAT_SUM))
    for k in range(40):
        # (one folder for both: its path is in the cache name)
        root = os.path.join(folder, f"path{k}")
        d = _slideshow_spec(rng)
        files = {}
        for s in d["slides"]:
            s["image"] = "{root}/" + s["image"].split("/")[-1]
            if rng.random() < 0.7:
                files[s["image"][7:]] = "pic" * rng.randint(0, 9)
        if isinstance(d["audio"], str) and d["audio"]:
            d["audio"] = "{root}/song.mp3"
            files["song.mp3"] = "mp3"
        out.append(C("slideshow.output_path", d, rng.choice(["NTSC", "PAL"]), rng.choice(["16:9", "4:3"]),
                     rng.choice(["{root}", "", "/p"]), root, files, rng.choice(["{root}/cache", "/c"])))
    for k in range(60):
        n = rng.choice([1, 2, 5, 60, 61, 130]) if k % 4 == 0 else None
        d = _slideshow_spec(rng, n)
        out.append(C("slideshow.render", d, rng.choice(["NTSC", "PAL"]), rng.choice(["16:9", "4:3"]),
                     os.path.join(folder, f"render{k}-{{impl}}"), rng.choice([None, None, None, 1, 2, 3]),
                     k % 5 == 0, FLOAT_SUM))
    for data, facts in _projects(rng, 150, ("slideshow",)):
        answers = {p: rng.choice([{"duration": 30.0}, {"duration": 3}, {}, "error", {"duration": 0.5}])
                   for p in ["/p/media/song.mp3", "/p/media/a.mp3", "/p/media/b.mp3"]}
        if isinstance(data, dict) and rng.random() < 0.6:
            data = copy.deepcopy(data)
            for t in data.get("titles") or []:
                if isinstance(t, dict) and isinstance(t.get("slideshow"), dict):
                    t["slideshow"]["fit_to_audio"] = True
                    t["slideshow"].setdefault("audio", "media/song.mp3")
                    if rng.random() < 0.3:
                        t["slideshow"]["auto_chapters"] = False
                    if rng.random() < 0.3:
                        t.setdefault("audio_tracks", [{"lang": "ja"}, {"source": "media/x.ac3"}])
        out.append(C("slideshow.apply", data, facts, answers))
    return out


def videots_cases(rng):
    out = []
    for c in ["#000000", "#FFFFFF", "#ff0000", "#00FF0080", "#123456", "#80808000", "#abcdefff", "abcdef", "#12345",
              "#xyzxyz", "#-1-2-3", "", "#ffffff7", "##ffffff", "#ＦＦＦＦＦＦ"]:
        out.append(C("videots.ycc", c))
    for _ in range(60):
        out.append(C("videots.ycc", "#" + "".join(rng.choice("0123456789abcdefABCDEF") for _ in range(
            rng.choice([6, 8])))))
    for s in [0, 1.0, 60, 3599.97, 7200.0, 0.001, -1.0, 1e9, float("nan")]:
        for fps in [[30000, 1001], [25, 1], [24000, 1001], [60000, 1001], [24, 1], [50, 1]]:
            out.append(C("videots.clock", s, fps))
    for data, facts in _projects(rng, 400, ("menus",)):
        answers = {p: rng.choice([{"duration": 30.0}, {"duration": 0.4}, {}, {"duration": 4000}])
                   for p in ["/p/media/bg.mp4", "/p/media/song.mp3", "/p/media/loop.mov", "/p/media/a.mp4"]}
        out.append(C("videots.built", data, facts, answers))
    return out


def titlebuttons_cases(rng):
    out = []
    for data, facts in _projects(rng, 300, ("buttons",)):
        if isinstance(data, dict) and rng.random() < 0.5:
            data = copy.deepcopy(data)
            for t in data.get("titles") or []:
                if isinstance(t, dict) and rng.random() < 0.4:
                    t["buttons"] = [
                        {"id": f"b{i}", "start": rng.choice([0, 1.5, 10, 20.02, 33.3667]),
                         **({"end": rng.choice([40, 60.5, 21])} if rng.random() < 0.6 else {}),
                         "x": rng.randint(0, 600), "y": rng.randint(0, 400), "width": rng.randint(8, 200),
                         "height": rng.randint(8, 100), "action": rng.choice(["menu:main", "title:t1", "stop"])}
                        for i in range(rng.randint(1, 5))]
                    if rng.random() < 0.3:
                        t["button_colors"] = {"highlight": rng.choice(["#FF0000", "#00ff0080"]),
                                              "select": rng.choice(["#0000FF", "#ffffff10"])}
        out.append(C("titlebuttons.built", data, facts, {"t4": "pulldown"} if rng.random() < 0.2 else {}))
    for k in range(200):                        # (titles whose buttons the build takes)
        titles = []
        for i in range(rng.randint(1, 3)):
            starts = sorted(rng.sample([0, 2, 5.5, 10.01, 33.3667, 47], rng.randint(1, 4)))
            buttons = []
            for j, st in enumerate(starts):
                b = {"id": f"b{i}{j}", "start": st, "x": rng.randint(0, 600), "y": rng.randint(0, 400),
                     "width": rng.randint(8, 200), "height": rng.randint(8, 100),
                     "action": rng.choice(["menu:main", f"title:t{i + 1}", "stop", "chapter:t1:1"])}
                if rng.random() < 0.4:
                    b["end"] = rng.choice([e for e in (80, 120.5, 200) if e > st + 1])
                buttons.append(b)
            t = {"id": f"t{i + 1}", "source": rng.choice(["a.mp4", "b.mkv"]), "buttons": buttons}
            if rng.random() < 0.3:
                t["button_colors"] = {"highlight": rng.choice(["#FF0000", "#00ff0080", "#123456"]),
                                      "select": rng.choice(["#0000FF", "#ffffff10"])}
            titles.append(t)
        data = {"version": 1, "disc": {"standard": rng.choice(["NTSC", "PAL"]),
                                       "aspect": rng.choice(["4:3", "16:9"]), "label": "BUTTONS"},
                "titles": titles, "menus": [{"id": "main", "buttons": [
                    {"id": "go", "label": "Go", "x": 100, "y": 100, "action": "title:t1"}]}]}
        out.append(C("titlebuttons.built", data, _facts(every_file=True),
                     {"t2": "pulldown"} if k % 5 == 0 else {}))
    return out


def linkfx_cases(rng, folder=None):
    folder = _folder("linkfx", folder)
    out = []
    for k, (data, facts) in enumerate(_projects(rng, 150, ("menus",))):
        if isinstance(data, dict) and rng.random() < 0.5:
            data = copy.deepcopy(data)
            for m in data.get("menus") or []:
                for b in (m.get("buttons") or []) if isinstance(m, dict) else []:
                    if isinstance(b, dict) and rng.random() < 0.4:
                        b["transition_effect"] = rng.choice(["dissolve", "wipeleft", "random", "circleopen"])
                        if rng.random() < 0.5:
                            b["transition_duration"] = rng.choice([0.5, 2, 1.25])
        out.append(C("linkfx.built", data, facts, os.path.join(folder, f"fx{k}-{{impl}}"),
                     rng.choice([None, None, None, 1, 2])))
    return out


def bdmenu_cases(rng):
    out = []
    for data, facts in _projects(rng, 350, ("menus",)):
        # (a size without a height, or none at all, is a picture that cannot
        # be read: §411)
        sizes = {p: rng.choice([{"width": rng.choice([300, 1920, 77, 8]), "height": rng.choice([40, 1080, 9])}] * 6
                               + [{"width": 300}, {}, {"width": 0, "height": 40}, {"height": 40}])
                 for p in ["/p/media/btn.png", "/p/media/hl.png", "/p/media/logo.png"]}
        if isinstance(data, dict) and rng.random() < 0.4:
            data = copy.deepcopy(data)
            disc = data.get("disc")
            if isinstance(disc, dict):
                disc["format"] = "bluray"
                if rng.random() < 0.5:
                    disc["bluray"] = {"video": rng.choice(["720", "1080"])}
            for m in data.get("menus") or []:
                for b in (m.get("buttons") or []) if isinstance(m, dict) else []:
                    if isinstance(b, dict) and rng.random() < 0.3:
                        b["image"] = rng.choice(["media/btn.png", "media/other.png"])
                        b.pop("label", None)
                    if isinstance(b, dict) and rng.random() < 0.1:
                        b["action"] = rng.choice(["angle:2", "angle:9"])     # (§410)
        out.append(C("bdmenu.built", data, facts, sizes))
    for _ in range(150):
        w, h = rng.randint(1, 24), rng.randint(1, 16)
        look = bytearray()
        for _ in range(w * h):
            a = rng.choice([0, 0, 0, 255, 128, 1, 254])
            look += bytes([rng.randrange(256) * (a > 0), rng.randrange(256) * (a > 0), rng.randrange(256), a])
        rects = []
        for _ in range(rng.randint(0, 4)):
            x0, y0 = rng.randrange(w), rng.randrange(h)
            rects.append([x0, y0, rng.randint(x0, w - 1), rng.randint(y0, h - 1)])
        pixels = bytes(rng.choice([0, 1]) for _ in range(w * h))
        out.append(C("bdmenu.pixels", look.hex(), w, h, pixels.hex(), rects,
                     rng.choice(["#FF0000", "#00ff0080", "#ffffff00"]), rng.choice(["#0000FF", "#12345678"]),
                     rng.choice(["play", "b1"])))
    return out


def _paged():
    """Chapter menus whose pages have something of their own (§471)."""
    own = {"title": "Second", "background": "media/two.png", "background_color": "#112233", "audio": None, "duration": 9,
           "select_color": "#445566", "text_color": "#ABCDEF"}
    out = []
    for pages, more in [([None, own], {}), ([own], {"background_video": "media/bg.mp4", "animated_thumbnails": True}),
                        ([{"background_video": "media/m.mp4"}, None, own], {"background": "media/bg.png", "audio": "media/a.wav"}),
                        ([{"background": None, "background_video": None}, {}], {"background_video": "media/bg.mp4"}),
                        ([None] * 9 + [own], {"animated_thumbnails": True}), ([{"title": ""}, {"nope": 1}], {}), ([], {}), (None, {}), ("x", {}),
                        ([{"background": "media/x.png", "background_video": "media/m.mp4"}], {"title": "All", "highlight_color": "#010203"})]:
        for base, k in ((RICH, 0), (RICH, 4), (SMALL, 0)):
            m = copy.deepcopy(base)
            cm = m["titles"][k].get("auto_chapter_menu")
            m["titles"][k]["auto_chapter_menu"] = {**(cm if isinstance(cm, dict) else {}), **more, "chapters_per_page": 4, "pages": pages}
            out.append(m)
    m = copy.deepcopy(SMALL)
    m["disc"]["chapter_menu"] = {"pages": [own], "background": "media/d.png"}
    out.append(m)
    # an ordinary menu's pages
    page = {"background": "media/two.png", "background_color": "#112233", "audio": "media/p.mp3"}
    for looks in ([None, page], [{"background_video": "media/m.mp4"}, None, page], [{"background": None, "background_video": None, "audio": None}],
                  [{}, {"background_color": "#445566"}], [None] * 5 + [page], [{"nope": 1}], [{"background_color": None}], [], None, "x",
                  [{"background": "media/x.png", "background_video": "media/m.mp4"}]):
        for more in ({}, {"background_video": "media/bg.mp4", "background_adjust": {"brightness": 0.2}}, {"audio": "media/a.wav", "duration": 20}):
            m = copy.deepcopy(RICH)
            m["menus"][0].update(page_looks=looks, **more)
            out.append(m)
    return out


def convertmenu_cases(rng, folder=None):
    folder = _folder("convertmenu", folder)
    out = []
    for m in _paged():
        for t in m["titles"]:
            if t.get("auto_chapter_menu"):
                out.append(C("convertmenu.convert", m, _facts(), t["id"]))
    for k, (data, facts) in enumerate(_projects(rng, 300, ("auto_chapter_menu",))):
        tids = [t.get("id") for t in (data.get("titles") or []) if isinstance(t, dict)] \
            if isinstance(data, dict) else []
        tid = rng.choice(tids + ["nope", "t1", "only"]) if tids else "t1"
        if isinstance(data, dict) and rng.random() < 0.15:
            data = copy.deepcopy(data)
            data.pop("menus", None)
        out.append(C("convertmenu.convert", data, facts, tid))
        if k % 6 == 0:
            out.append(C("convertmenu.page_ids", data, facts, ["chapters_t1", "cm", "main", "chapters_t5", "x"]))
    for k, base in enumerate([RICH, SMALL, TIGHT]):
        for tid in ["t1", "t5", "only", "t2"]:
            out.append(C("convertmenu.convert_file", os.path.join(folder, f"file{k}{tid}-{{impl}}"),
                         json.dumps(base, ensure_ascii=False, indent=1), _facts(every_file=tid != "t2"), tid))
    out.append(C("convertmenu.convert_file", os.path.join(folder, "bad-{impl}"), "{nope", _facts(), "t1"))
    long = copy.deepcopy(SMALL)
    long["titles"][0]["id"] = "x" * 96
    long["titles"][0]["auto_chapter_menu"] = True
    out.append(C("convertmenu.convert", long, _facts(), "x" * 96))
    # (§411: titles that are not a list of objects, ids that are not strings)
    for data in [[1], "x", None, {"titles": None}, {"titles": [[1]]}, {"titles": {"id": "t1"}},
                 {"titles": [{"id": "t1"}, "t2"]}, dict(copy.deepcopy(SMALL), titles=[["only"]]),
                 {"titles": [{"id": 5}, {"id": ["a", 1]}, {}, {"id": None}, {"id": 2.5}, {"id": True}]}]:
        for tid in ["only", "nope"]:
            out.append(C("convertmenu.convert", data, _facts(), tid))
    return out


def printables_cases(rng, folder=None):
    folder = _folder("printables", folder)
    fonts = []
    frng = random.Random("printables-fonts")
    for k in range(4):
        path = os.path.join(folder, f"face{k}.ttf")
        with open(path, "wb") as f:
            f.write(_face_bytes(frng, "Parity Sans", "Regular", 400, False, False))
        fonts.append(path)
    out = []
    for k, (data, facts) in enumerate(_projects(rng, 120, ("chapters",))):
        f = dict(facts)
        if rng.random() < 0.5:
            f["files"] = ["/p/media/bg.png", "/p/media/bg.mp4", "/p/media/a.mp4"]
        out.append(C("printables.make", data, f, os.path.join(folder, f"print{k}-{{impl}}"),
                     rng.choice([["jacket", "label"], ["jacket"], ["label"], []]),
                     rng.choice([None, None, "dvd", "bluray", "cd"]), rng.choice(["a4", "a4", "letter", "b5"]),
                     rng.choice(fonts + [os.path.join(folder, "missing.ttf"), folder]),
                     rng.choice([None] * 6 + [1, 3])))
    # long programmes (named chapters, many titles: two columns, cut lines)
    # and a menu whose background is a video (a frame of it is taken)
    names = ["Opening", "第一楽章 アレグロ・ノン・トロッポ", "Intermission and a very long chapter name that runs on",
             "", "Finale", "Ünïcode ☆ Encore", "x" * 90]
    for k, (data, facts) in enumerate(_projects(rng, 40, ("chapters",))):
        if isinstance(data, dict) and isinstance(data.get("titles"), list) and data["titles"] \
                and isinstance(data["titles"][0], dict):
            data = copy.deepcopy(data)
            first = data["titles"][0]
            first["chapters"] = [{"time": f"00:{j // 60:02d}:{j % 60:02d}.5", "name": rng.choice(names)}
                                 for j in range(rng.choice([3, 12, 40, 90]))]
            first.pop("clips", None)
            for j in range(rng.choice([0, 3, 8])):
                data["titles"].append({**copy.deepcopy(first), "id": f"extra{j}",
                                       "name": rng.choice(names[:3] + ["Bonus"]) + f" {j}"})
            if rng.random() < 0.5 and isinstance(data.get("menus"), list) and data["menus"] \
                    and isinstance(data["menus"][0], dict):
                data["menus"][0]["background_video"] = "media/bg.mp4"
                data["menus"][0].pop("background", None)
        f = dict(facts)
        f["files"] = ["/p/media/bg.mp4"]
        out.append(C("printables.make", data, f, os.path.join(folder, f"long{k}-{{impl}}"),
                     rng.choice([["jacket", "label"], ["jacket"]]), rng.choice([None, "dvd", "bluray"]),
                     rng.choice(["a4", "letter"]), rng.choice(fonts), rng.choice([None] * 8 + [1, 2])))
    for k in range(25):
        images = [[bytes(rng.randrange(256) for _ in range(rng.randint(0, 40))).hex(), rng.randint(1, 3000),
                   rng.randint(1, 3000)] for _ in range(rng.randint(0, 3))]
        out.append(C("printables.pdf", os.path.join(folder, f"pdf{k}-{{impl}}"),
                     [rng.uniform(100, 900), rng.uniform(100, 900)], images,
                     rng.choice(["q 1 0 0 1 0 0 cm /Im0 Do Q\n", "", "0.5 G 0.4 w 1 2 3 4 re S\n", "é"])))
    mm = [0, 1, 10, 25.4, 120.0, 129.5, 14, 0.1, 2.5, 22]
    out.append(C("printables.small", mm, [0, 7, 9, 11, 18, 30, 14.5, 1.0, -2, 1e3],
                 [0, 59.5, 60.5, 61, 3599.5, 3600, 7322.4, -1, 0.5, 1.5, 86400 * 3, float("nan")]))
    return out


PSD_ACTION_NAMES = ["Play", "play all", "Play Movie", "PLAY EVERYTHING", "Next", "next page", ">>", "Prev",
                    "previous page", "<", "Chapter 3", "scene 07", "ch0", "ch 12", "Audio 2", "audio9",
                    "Subtitles off", "subtitle 33", "subtitle 1", "t2", "Clips", "main", "Extras", "chapters_t1",
                    "cm", "Hello", "", "  Play  ", "Ｐｌａｙ", "chapter ٣", "audio ٢", "Play Movie Now",
                    "Bouton 'un'", "x" * 50, "Ünïcode Name!!", "__a__", "--"]


def _psd_menu_doc(rng):
    """A document laid out as a menu: "(+)" button groups with their "(=1)"
    highlight, "(%)" thumbnail and artwork layers, sometimes in "(page)"
    groups, over a background layer."""
    from tests import psd_writer
    w, h = rng.choice([(72, 48), (64, 48), (85, 48), (40, 30)])

    def pixel(name, visible=True):
        left, top = rng.randint(-4, w - 4), rng.randint(-4, h - 4)
        right, bottom = left + rng.choice([0, 3, 8, 12, 30]), top + rng.choice([2, 5, 9])
        lw, lh = max(0, right - left), max(0, bottom - top)
        return psd_writer.Pixel(name, psd_writer.pattern(lw, lh, rng.randint(0, 99)) if lw and lh else b"",
                                (left, top, right, bottom), visible=visible, opacity=rng.choice([255, 255, 128]),
                                blend=rng.choice([b"norm", b"norm", b"mul "]))

    def button():
        name = rng.choice(["(+) Play", "(+) Chapter 2", "(+) Next", "(+) prev", "(+) Extras", "(+)", "(+) t2",
                           "(+) audio 2", "(+) Hello", "(+)Play"])
        kids = []
        if rng.random() < 0.7:
            kids.append(pixel(rng.choice(["(=1) hl", "(=2)", "(=3) more"]), visible=rng.random() < 0.3))
        if rng.random() < 0.4:
            kids.append(pixel("(%) thumb", visible=rng.random() < 0.5))
        for _ in range(rng.randint(0, 2)):
            kids.append(pixel(rng.choice(["label", "Layer 1"]), visible=rng.random() < 0.9))
        return psd_writer.Group(name, kids, visible=rng.random() < 0.9)

    top = [button() for _ in range(rng.randint(0, 3))]
    if rng.random() < 0.4:
        for n in range(rng.randint(1, 2)):
            top.append(psd_writer.Group(rng.choice(["(page) One", "(PAGE) two", "(page)"]),
                                        [button() for _ in range(rng.randint(0, 2))] + [pixel("art")],
                                        visible=rng.random() < 0.7))
    if rng.random() < 0.2:
        top.append(pixel("(=1) stray"))
    top.append(pixel("Background"))
    composite = psd_writer.pattern(w, h, rng.randint(0, 9)) if rng.random() < 0.6 else None
    return psd_writer.build_psd(w, h, top, composite=composite, resources=_psd_resources(rng))


def psdmenu_cases(rng, folder=None):
    folder = _folder("psdmenu", folder)
    out = []
    projects = [RICH, SMALL, BLURAY, {"version": 1, "disc": {"standard": "PAL"}},
                {"disc": {"standard": "NTSC", "aspect": "4:3"}, "titles": [{"id": "only", "name": 5}]},
                {"disc": {"standard": "SECAM"}}, {"disc": {"standard": "NTSC"}, "titles": [],
                                                  "menus": [{"id": "Main"}]}]
    for k in range(200):
        raw = _psd_doc(rng) if rng.random() < 0.8 else None
        names = rng.sample(PSD_ACTION_NAMES, 5)
        out.append(C("psdmenu.parts", raw and raw.hex(), names, rng.choice([[], ["play"], ["play", "play_2"]]),
                     rng.choice(projects[:3] + projects[4:5]), rng.random() < 0.5))
    for k in range(120):
        raw = _psd_doc(rng)
        path = os.path.join(folder, f"doc{k}.psd")
        with open(path, "wb") as f:
            f.write(raw)
        data = copy.deepcopy(rng.choice(projects))
        mid = rng.choice(["main", "psd", "extras"])
        if rng.random() < 0.3 and isinstance(data.get("menus"), list):
            data["menus"].append({"id": mid, "buttons": [{"id": "play", "action": "title:t2", "nav": {"up": "x"}}],
                                  "texts": [], "default_button": rng.choice(["play", "gone"]), "shapes": []})
        out.append(C("psdmenu.import", path, data, mid, os.path.join(folder, f"imp{k}-{{impl}}"),
                     rng.choice([".", "menus", "a/b"])))
    for k in range(150):
        path = os.path.join(folder, f"menu{k}.psd")
        with open(path, "wb") as f:
            f.write(_psd_menu_doc(rng))
        data = copy.deepcopy(rng.choice(projects[:5] + projects[6:]))
        mid = rng.choice(["main", "psd"])
        if rng.random() < 0.4 and isinstance(data.get("menus"), list):
            data["menus"].append({"id": mid, "buttons": [{"id": "play", "action": "title:t2", "nav": {"up": "x"}}],
                                  "texts": [], "default_button": rng.choice(["play", "gone"]), "shapes": [],
                                  "psd": "old.psd"})
        out.append(C("psdmenu.import", path, data, mid, os.path.join(folder, f"menu{k}-{{impl}}"),
                     rng.choice([".", "menus"])))
    # (§411: a standard that is not NTSC or PAL, or none, said before the
    # file is read)
    for k, data in enumerate([{"disc": {"standard": "ntsc"}}, {"disc": {"standard": 5}}, {"disc": {}},
                              {"disc": "NTSC"}, {"titles": []}, [1], {"disc": {"standard": None}},
                              {"disc": {"standard": ["NTSC"]}}]):
        out.append(C("psdmenu.import", os.path.join(folder, "menu0.psd"), data, "main",
                     os.path.join(folder, f"std{k}-{{impl}}"), "."))
    return out


# -- step 7b (DECISIONS §414) ------------------------------------------------------------

def _root7(folder, name, k):
    return os.path.join(folder, f"{name}{k}", "{impl}")


# usertemplates and userstyles

_MEDIA7 = ["media/bg.png", "media/bg.PNG", "media/clip.mp4", "media/song.MP3", "media/font.ttf", "media/a b.jpg",
           "media/sub/bg.png", "media/notes.txt", "media/dir.png", "pics/bg.png", "media/x.psd"]


def _menu7(rng):
    files = _MEDIA7 + ["../outside.png", "/abs/path.png", "media/missing.png", "media/bg.png\n", "media/İcon.png",
                       "media/K.tiff", "media/ſong.aıff"]
    actions = ["title:t1", "title:t9", "menu:main", "menu:gone", "menu:main:play", "playlist:p1", "playlist:zz",
               "commands:s1", "commands:none", "chapter:t1:2", "chapter:t9:1", "playall", "stop", "audio:2",
               "subtitle:off", None, 5, "chapter"]
    buttons = []
    for j in range(rng.randint(0, 4)):
        b = {"id": f"b{j}", "action": rng.choice(actions)}
        if rng.random() < 0.4:
            b["override"] = rng.choice(actions)
        if rng.random() < 0.3:
            b["transition"] = {"kind": "fade"}
        if rng.random() < 0.5:
            b["picture"] = rng.choice(files)
        buttons.append(b)
    menu = {"id": rng.choice(["main", "Menu One", "", None, 7]), "buttons": buttons,
            "background": rng.choice(files), "texts": [{"text": rng.choice(["Hello", "media/bg.png", "x.mp4"])}]}
    if rng.random() < 0.5:
        menu["end_action"] = rng.choice(actions)
    if rng.random() < 0.1:
        menu["buttons"] = rng.choice([{}, None, "x"])
    if rng.random() < 0.05:
        menu = rng.choice([[], "menu", None])
    return menu


def _project7(rng):
    p = {"titles": [{"id": "t1", "auto_chapter_menu": rng.choice([True, False, {"id": "cm"}, {}, None, "x"])},
                    {"id": "t2"}],
         "menus": [{"id": "main"}, {"id": "other"}], "playlists": [{"id": "p1"}],
         "scripts": rng.choice([{"s1": "x"}, None, {}, ["s1"]])}
    r = rng.random()
    if r < 0.05:
        p["titles"] = [{"id": 5, "auto_chapter_menu": {"id": 9}}]
    elif r < 0.1:
        p["titles"] = [{"name": "no id"}]
    elif r < 0.13:
        p = {}
    return p


def _project_files7(rng):
    files = {}
    for m in _MEDIA7:
        if rng.random() < 0.8:
            files["proj/" + m] = None if m == "media/dir.png" else rng.choice(["abc", "hello", "", "abc\n"])
    if rng.random() < 0.5:
        files["outside.png"] = "out"
    return files


def _templates_lib7(rng):
    files = {}
    for tid, text in [("old", json.dumps({"name": "Old one", "menu": {"id": "m", "buttons": [{"id": "b"}]}})),
                      ("named_none", json.dumps({"menu": {"buttons": []}})),
                      ("damaged", "{not json"), ("listy", "[1, 2]"), ("nomenu", json.dumps({"name": "x"})),
                      ("menunotdict", json.dumps({"name": "x", "menu": 5})),
                      ("withfile", json.dumps({"name": "With file", "menu": {
                          "id": "w", "background": "files/bg.png", "buttons": [
                              {"id": "a", "action": "title:t1", "picture": "files/bg.png"},
                              {"id": "b", "action": "menu:gone", "override": "title:t9", "transition": {}},
                              {"id": "c", "picture": "files/missing.png"}, {"id": "d", "picture": "files/x/y.png"}],
                          "end_action": "playlist:zz"}})),
                      ("big", json.dumps({"name": "Big", "menu": {"id": "b", "buttons": [{"id": "n"}],
                                                                  "x": 10 ** 30}})),
                      ("projects", json.dumps({"name": "P", "menu": {"buttons": []}}))]:
        if rng.random() < (0.15 if tid in ("listy", "menunotdict", "named_none") else 0.7):
            files[f"lib/{tid}/template.json"] = text
    if "lib/withfile/template.json" in files:
        files["lib/withfile/files/bg.png"] = rng.choice(["abc", "different"])
    if rng.random() < 0.3:
        files["lib/nofile"] = None
    if rng.random() < 0.3:
        files["lib/stray.txt"] = "x"
    return files


def usertemplates_cases(rng, folder=None):
    """usertemplates (step 7b, §414): menus saved as templates from a
    project folder (files copied, names made unique), listed, applied to
    another project (files placed in media/, links it lacks made "stop")
    and deleted, in a library written for the case, damaged templates
    included; the link targets, the link check and the file names alone."""
    folder = _folder("usertemplates", folder)
    out = []
    for k in range(120):
        files = _project_files7(rng)
        files.update(_templates_lib7(rng))
        if rng.random() < 0.3:
            files["proj2/media/bg.png"] = rng.choice(["abc", "zzz"])
        ops = []
        for _ in range(rng.randint(1, 6)):
            r = rng.random()
            if r < 0.35:
                ops.append(["save", _menu7(rng), rng.choice(["My Menu", "", None, "  spaced  ", "日本語のメニュー",
                                                               "x" * 100, "With file", 5, "Old one"]),
                            rng.choice(["proj", "proj", "nowhere"])])
            elif r < 0.5:
                ops.append(["list"])
            elif r < 0.75:
                ops.append(["apply", rng.choice(["withfile", "old", "my_menu"] * 3 + ["withfile", "old", "my_menu", "menu", "damaged", "listy", "nomenu",
                                                 "menunotdict", "big", "gone", "projects", "../x", "", None, 5,
                                                 "abc\n", "Upper", "named_none", "my_menu_2"]),
                            _project7(rng), rng.choice(["proj2", "proj"]), rng.choice(["new", "main", "m"])])
            elif r < 0.9:
                ops.append(["delete", rng.choice(["old", "my_menu", "gone", "", None, "projects", "withfile",
                                                  "nofile", "stray.txt", 3])])
            else:
                ops.append(["folder", rng.choice(["ok", "a" * 64, "a" * 65, "-x", "x-y_z", "x.y", None, [], "projects"])])
        out.append(C("usertemplates.run", _root7(folder, "t", k), files, ops, sys.version_info[1]))
    actions = ["title:t1", "title:t2", "menu:main", "menu:cm", "menu:chapters_t1", "menu:main:play", "playlist:p1",
               "commands:s1", "chapter:t1:3", "chapter:t3:1", "chapter", "chapter:", "stop", "audio:1", "", None, 3,
               "title", "menu:", "title:t1:extra", ["title:t9"]]
    for _ in range(150):
        r = rng.random()
        if r < 0.35:
            out.append(C("usertemplates.pure", "targets", _project7(rng)))
        elif r < 0.6:
            t = sorted({rng.choice(actions[:8]) for _ in range(rng.randint(0, 5))})
            out.append(C("usertemplates.pure", "link_ok", rng.choice(actions), t))
        elif r < 0.85:
            name = rng.choice(["a", "media/x", "", "b.c"]) + rng.choice(
                [".png", ".PNG", ".mpeg", ".mpg", ".aif", ".aiff", ".tif", ".tiff", ".jpe", ".TS", ".m2ts",
                 ".png\n", ".png\n\n", ".pngx", ".ıPG", ".tıff", ".PSB", ".ttc", ".mkv ", ""])
            out.append(C("usertemplates.pure", "file_like", name))
        else:
            out.append(C("usertemplates.pure", "slug", rng.choice(ODD) + rng.choice(["My Menu", "ABC-def", "", "__"])))
    for _ in range(30):
        env = {"ONCEMORE_TEMPLATES": rng.choice([None, "", "/t/lib"]),
               "ONCEMORE_STYLES": rng.choice([None, "", "/s/lib"]),
               "XDG_DATA_HOME": rng.choice([None, "", "/xdg", "rel/xdg"]),
               "HOME": rng.choice(["/home/u", "/"])}
        out.append(C("usertemplates.library", env))
    return out


def _style_props7(rng):
    if rng.random() < 0.5:
        return {"font": rng.choice(["fonts/Parity-Regular.ttf", "fonts/Parity-Bold.ttf", "./fonts/../fonts/Parity-Regular.ttf"]),
                "bold": rng.choice([True, False, 1]), "italic": rng.choice([True, False, None]), "size": 30}
    props = {}
    for k in ["font", "size", "color", "outline", "outline_width", "shadow", "shadow_offset", "bold", "italic",
              "letter_spacing", "kerning", "x", "text", "id"]:
        if rng.random() < 0.35:
            props[k] = {"font": rng.choice(["fonts/Parity-Regular.ttf", "fonts/missing.ttf", "../outside.ttf",
                                            "fonts", "", None, "fonts/notafont.ttf", 5]),
                        "size": rng.choice([24, 0, None, 36.5]), "bold": rng.choice([True, False, None, 1]),
                        "italic": rng.choice([True, False, None])}.get(k, rng.choice(["#fff", 2, None, [1, 2], False]))
    return props


def userstyles_cases(rng, folder=None):
    """userstyles (step 7b, §414): styles saved from a project's element
    (its font and the face it is drawn with copied, found next to it or
    through the font list given by the case), listed, applied (fonts put
    in media/, not twice) and deleted; damaged styles included."""
    folder = _folder("userstyles", folder)
    out = []
    for k in range(90):
        fam = rng.choice(["Parity Sans", "Parity Serif"])
        files = {}
        for sub, weight, italic, bold in FACE_STYLES[:4]:
            if sub == "Regular" or rng.random() < 0.6:
                files[f"proj/fonts/Parity-{sub.replace(' ', '')}.ttf"] = {
                    "hex": _face_bytes(rng, fam, sub, weight, italic, bold).hex()}
        files["proj/fonts/notafont.ttf"] = "not a font"
        files["outside.ttf"] = "x"
        for sid, text in [("old", json.dumps({"name": "Old", "props": {"size": 20}})),
                          ("withfont", json.dumps({"name": "F", "props": {"font": "files/Parity-Regular.ttf",
                                                                           "bold": True}})),
                          ("damaged", "{"), ("listy", "[]"), ("noprops", json.dumps({"name": "n"})),
                          ("fontint", json.dumps({"props": {"font": 5}})),
                          ("propsint", json.dumps({"props": 5})),
                          ("badfont", json.dumps({"props": {"font": "files/a/b.ttf"}}))]:
            if rng.random() < 0.6:
                files[f"styles/{sid}/style.json"] = text
        if "styles/withfont/style.json" in files:
            files["styles/withfont/files/Parity-Regular.ttf"] = rng.choice(["regular", "abc"])
            files["styles/withfont/files/Parity-Bold.ttf"] = "bold"
        if rng.random() < 0.3:
            files["proj2/media/Parity-Regular.ttf"] = rng.choice(["regular", "zzz"])
        ops = []
        for _ in range(rng.randint(1, 5)):
            r = rng.random()
            if r < 0.4:
                props = _style_props7(rng) if rng.random() < 0.9 else rng.choice([None, [], "x"])
                ops.append(["save", props, rng.choice(["Title text", "", None, "  ", "スタイル", "Old"]),
                            rng.choice(["proj", "proj", "nowhere"])])
            elif r < 0.55:
                ops.append(["list"])
            elif r < 0.8:
                ops.append(["apply", rng.choice(["old", "withfont", "damaged", "listy", "noprops", "fontint",
                                                 "propsint", "badfont", "title_text", "gone", "", None, "../x", 4]),
                            rng.choice(["proj2", "proj"])])
            else:
                ops.append(["delete", rng.choice(["old", "title_text", "gone", None, "withfont"])])
        fc = rng.choice([None, {"out": ""}, {"error": True}, {"out": "/nowhere/x.ttf: Parity Sans\n"}])
        out.append(C("userstyles.run", _root7(folder, "s", k), files, ops, fc, sys.version_info[1]))
    return out


# discimage

def discimage_cases(rng, folder=None):
    """discimage (step 7b, §414): udfkit's writers and reader called as
    oncemore calls them (ecc on for a DVD unless said), their answers and
    their errors (as oncemore's library_failed) given by the case."""
    out = []
    for _ in range(120):
        name = rng.choice(["write_dvd", "write_dvd", "plan_dvd", "write_bluray", "volume_names"])
        args = {"write_dvd": ["/d/DVD", "/d/out.iso", rng.choice(["LABEL", "", "日本"])],
                "write_bluray": ["/d/BD", "/d/bd.iso", "BD"], "plan_dvd": ["/d/DVD"],
                "volume_names": ["/d/x.iso"]}[name]
        kw = {}
        if name in ("write_dvd", "write_bluray"):
            for key, vals in [("shift", [0, 16, None]), ("ecc", [True, False]), ("udf_label", ["X", None]),
                              ("udf_name", ["n"])]:
                if rng.random() < 0.3:
                    kw[key] = rng.choice(vals)
        answer = rng.choice([{"ok": None}, {"ok": {"sectors": 10, "files": ["A"]}}, {"ok": [1, 2]},
                             {"udf": "the folder holds no VIDEO_TS"}, {"udf": ""},
                             {"raise": "OSError", "message": "disk full"},
                             {"raise": "ValueError", "message": "bad"}])
        out.append(C("discimage.call", name, args, kw, answer))
    return out


# discread: DVD-Video discs made up (IFOs, VOBs, ISO 9660 images)

def _bcd7(n):
    return ((n // 10) % 10) << 4 | (n % 10)


def _time7(rng, frames, rate):
    s, ff = divmod(frames, rate or 30)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    bits = {30: 0xC0, 25: 0x40}.get(rate, rng.choice([0x00, 0x80]))
    return bytes([_bcd7(h), _bcd7(m), _bcd7(s), _bcd7(ff) | bits])


def _vts7(rng, titles, sectors):
    """A titleset IFO: titles as lists of chapters (pgcn, pgn), program
    chains with their entry cells and cells (sectors within `sectors`)."""
    import struct
    rate = rng.choice([30, 30, 25, 0])
    d = bytearray(2048 * 2)
    d[:12] = b"DVDVIDEO-VTS"
    struct.pack_into(">II", d, 0xC8, 1, 2)
    d[0x200] = rng.choice([0, 1, 2]) << 4 | rng.choice([0, 3, 1]) << 2
    audio = rng.choice([[], [(0, 5, "en")], [(0, 1, "ja"), (6, 5, None)], [(4, 1, "de"), (2, 1, "fr"), (3, 1, "X1")],
                        [(0, 5, None)] * 9, [(6, 5, "en"), (0, 5, "en")], [(7, 1, "es")]])
    struct.pack_into(">H", d, 0x202, len(audio))
    for k, (codec, ch, lang) in enumerate(audio[:8]):
        d[0x204 + 8 * k] = codec << 5 | (4 if lang else 0)
        d[0x205 + 8 * k] = ch
        if lang:
            d[0x206 + 8 * k:0x208 + 8 * k] = lang.encode()
    n = len(titles)
    ptt = bytearray(struct.pack(">HHI", n, 0, 0) + bytes(4 * n))
    for k, chapters in enumerate(titles):
        struct.pack_into(">I", ptt, 8 + 4 * k, len(ptt))
        for pgcn, pgn in chapters:
            ptt += struct.pack(">HH", pgcn, pgn)
    struct.pack_into(">I", ptt, 4, len(ptt) - 1)
    d[2048:2048 + len(ptt)] = ptt
    npgc = max([p for t in titles for p, _ in t] + [1])
    npgc = min(npgc, 4)
    pgci = bytearray(struct.pack(">HHI", npgc, 0, 0) + bytes(8 * npgc))
    at = 0
    for k in range(npgc):
        struct.pack_into(">I", pgci, 8 + 8 * k + 4, len(pgci))
        ncells = rng.randint(1, 4)
        programs = rng.randint(1, ncells)
        entry = sorted(rng.sample(range(1, ncells + 1), programs))
        entry[0] = 1
        pgc = bytearray(0xEC)
        pgc[2], pgc[3] = programs, ncells
        play = 0xEC + programs + programs % 2
        struct.pack_into(">HH", pgc, 0xE6, 0xEC, play)
        pgc += bytes(entry) + bytes(programs % 2)
        for j in range(ncells):
            c = bytearray(24)
            c[0] = rng.choice([0, 0, 0, 0x50, 0x90, 0xD0])
            c[4:8] = _time7(rng, rng.randint(0, 4000), rate)
            first = min(at, sectors - 1)
            last = min(first + rng.randint(0, 2), sectors - 1)
            if rng.random() < 0.03:
                last = sectors + 5
            struct.pack_into(">I", c, 8, first)
            struct.pack_into(">I", c, 20, last)
            at = last + rng.choice([1, 1, 1, 2]) if rng.random() < 0.8 else 0
            pgc += c
        pgci += pgc
    struct.pack_into(">I", pgci, 4, len(pgci) - 1)
    d[4096:] = pgci
    return bytes(d)


def _disc7(rng, damage=False):
    """{name: bytes} of a DVD-Video VIDEO_TS: the VMG, one or two
    titlesets (IFO, BUP, VOBs of a few sectors)."""
    import struct
    files, tt = {}, []
    for v in range(1, rng.randint(1, 2) + 1):
        sectors = rng.randint(2, 12)
        titles = []
        for _ in range(rng.randint(1, 2)):
            titles.append([(rng.choice([1, 1, 2, 2, 3, 9]), rng.choice([1, 1, 2, 3, 7]))
                           for _ in range(rng.randint(0, 4))])
        files[f"VTS_{v:02d}_0.IFO"] = _vts7(rng, titles, sectors)
        files[f"VTS_{v:02d}_0.BUP"] = files[f"VTS_{v:02d}_0.IFO"]
        cut = sorted(rng.sample(range(1, sectors + 1), rng.randint(1, min(3, sectors))))
        if cut[-1] != sectors:
            cut.append(sectors)
        start = 0
        for j, end in enumerate(cut):
            files[f"VTS_{v:02d}_{j + 1}.VOB"] = bytes(rng.getrandbits(8) for _ in range(16)) * (128 * (end - start))
            start = end
        for k in range(len(titles)):
            tt.append((rng.choice([1, 1, 2]), len(titles[k]), v, k + 1 if rng.random() < 0.95 else 9))
    vmg = bytearray(2048 * 2)
    vmg[:12] = b"DVDVIDEO-VMG"
    struct.pack_into(">I", vmg, 0xC4, 1)
    struct.pack_into(">HHI", vmg, 2048, len(tt), 0, 8 + 12 * len(tt) - 1)
    for k, (angles, ptts, v, ttn) in enumerate(tt):
        struct.pack_into(">BBHHBBI", vmg, 2048 + 8 + 12 * k, 0x3C, angles, ptts, 0, v, ttn, 0)
    files["VIDEO_TS.IFO"] = bytes(vmg)
    if damage:
        name = rng.choice(sorted(n for n in files if n.endswith(".IFO")))
        r = rng.random()
        if r < 0.15:
            files.pop(name)
        elif r < 0.3:
            files[name] = files[name][:rng.choice([0, 12, 0x201, 0xC6, 2050, 4100])]
        else:
            files[name] = _damage(rng, files[name])
    return files


def _iso7(rng, files, label, damage=False, plain=False):
    """An ISO 9660 image of VIDEO_TS holding `files`."""
    names = sorted(files)
    at, place = 20, {}
    for n in names:
        place[n] = (at, len(files[n]))
        at += max(1, (len(files[n]) + 2047) // 2048)
    vts = _dir_record(b"\x00", 19, 2048, True) + _dir_record(b"\x01", 18, 2048, True)
    for n in names:
        lba, size = place[n]
        ident = n + ";1" if plain and rng.random() < 0.95 else rng.choice([n + ";1", n + ";1", n, n.lower() + ";1",
                                                                           n + ".;1"])
        vts += _dir_record(ident.encode(), lba, size, False)
    root = _dir_record(b"\x00", 18, 2048, True) + _dir_record(b"\x01", 18, 2048, True)
    if rng.random() < 0.3:
        root += _dir_record(b"AUDIO_TS", 19, 0, True)
    root += _dir_record(b"VIDEO_TS", 19, len(vts), not (damage and rng.random() < 0.2))
    img = bytearray(2048 * at)
    pvd = bytearray(2048)
    pvd[:7] = b"\x01CD001\x01"
    pvd[40:72] = label.encode("latin-1").ljust(32, b" ")[:32]
    pvd[156:190] = _dir_record(b"\x00", 18, 2048, True)
    img[16 * 2048:17 * 2048] = pvd
    img[17 * 2048:17 * 2048 + 7] = b"\xffCD001\x01"
    if rng.random() < (0.02 if plain else 0.2):     # (a supplementary descriptor before the primary)
        img[16 * 2048:17 * 2048], img[17 * 2048:18 * 2048] = b"\x02CD001\x01".ljust(2048, b"\0"), pvd
    img[18 * 2048:18 * 2048 + len(root)] = root
    img[19 * 2048:19 * 2048 + len(vts)] = vts
    for n in names:
        lba, size = place[n]
        img[lba * 2048:lba * 2048 + size] = files[n]
    if damage:
        how = rng.randint(0, 3)
        if how == 0:
            img[16 * 2048 + rng.randint(1, 5)] = 0x20
        elif how == 1:
            del img[rng.randint(16 * 2048, len(img)):]
        elif how == 2:
            k = 19 * 2048 + rng.randint(0, len(vts))
            img[k:k + 8] = bytes(8)
        else:
            img[18 * 2048 + rng.randint(0, len(root))] = rng.randint(0, 255)
    return bytes(img)


def _disc_layout7(rng, damage=False, plain=False):
    """(files of the case, the path to open): a VIDEO_TS folder, a folder
    holding one, or an ISO image."""
    disc = _disc7(rng, damage and rng.random() < 0.6)
    how = rng.choice(["iso", "iso", "folder", "parent", "lower", "empty", "missing", "file"])
    if plain and rng.random() < 0.9:
        how = rng.choice(["iso", "folder", "parent", "lower"])
    label = rng.choice(["MY_DISC", "", "  ", "WEDDING 2024", "ÉTÉ", "x" * 40])
    if how == "iso":
        return {"disc.iso": {"hex": _iso7(rng, disc, label, damage and rng.random() < 0.5).hex()}}, "disc.iso"
    if how == "file":
        return {"notadisc.iso": {"hex": bytes(rng.randint(0, 40000)).hex()}}, "notadisc.iso"
    if how == "empty":
        return {"Empty Disc": None}, "Empty Disc"
    if how == "missing":
        return {}, "nowhere"
    base = {"folder": "MY_DISC/VIDEO_TS", "parent": "My Disc/VIDEO_TS", "lower": "Disc/video_ts"}[how]
    files = {f"{base}/{n if how != 'lower' else n.lower()}": {"hex": b.hex()} for n, b in disc.items()}
    return files, base if how == "folder" else base.split("/")[0]


def discread_cases(rng, folder=None):
    """discread (step 7b, §414): DVD-Video discs made up (titlesets with
    their chapters, program chains, cells, angles and audio, as VIDEO_TS
    folders and ISO 9660 images) and damaged ones, read back (titles,
    label), titles copied out of the VOBs, and imported into projects
    (ffprobe's audio ids, encode's probe and check answered by the case);
    and frames_of on times of every kind."""
    folder = _folder("discread", folder)
    out = []
    for k in range(160):
        files, rel = _disc_layout7(rng, damage=k % 3 == 1)
        out.append(C("discread.read", _root7(folder, "r", k), files, rel))
    for k in range(80):
        files, rel = _disc_layout7(rng, damage=k % 4 == 1, plain=True)
        title = rng.choice([0, 0, 0, 1, -1, {"number": 1, "vts": 1, "ranges": [[0, 1], [3, 99]], "bytes": 10},
                            {"number": 2, "vts": 3, "ranges": [], "bytes": 0}])
        if rng.random() < 0.9:
            files["out"] = None
        if rng.random() < 0.2:
            files["out/title.vob.part"] = "stale"
        out.append(C("discread.copy", _root7(folder, "c", k), files, rel, title, rng.choice(["out/title.vob"] * 6
                                                                                             + ["nodir/t.vob"])))
    for k in range(110):
        files, rel = _disc_layout7(rng, damage=k % 5 == 1, plain=True)
        if rng.random() < 0.3:
            files["proj/media/MY_DISC/title-01.vob"] = "taken"
        data = rng.choice([{}, {}, {"disc": {"label": "KEEP", "aspect": "16:9"}, "titles": [{"id": "t1"}]},
                           {"titles": [{"id": "t1"}, {"id": "disc_t1"}], "menus": [{"id": "m"}]},
                           {"disc": {"first_play": "menu:m", "target": "DVD9"}, "version": 1},
                           {"titles": "x"}, {"titles": {}}, {"disc": "x"}, {"titles": [{"id": "t2", "name": "x"}]}])
        numbers = rng.choice([None, None, [], [1], [2, 1], [0], [5], [1, 1]])
        host = {"streams": {"title-01.vob": rng.choice(["0x80\n0x81\n", "0X88\n\n  0x80 \n", "", "0x1c0\n"]),
                            "title-02.vob": "0xa0\n0xa1\n0xa2\n"},
                "probe": rng.choice([{"width": 720, "height": 480, "codec": "mpeg2video"}, {}, "error"]),
                "gop": rng.choice([15, 18, None, 12.5]),
                "why": rng.choice([[], [None, "the picture is 1920x1080"], ["too wide"], [None, None, "x"]])}
        out.append(C("discread.import", _root7(folder, "i", k), files, rel, data, numbers, "proj",
                     rng.random() < 0.8, host))
    import struct
    for _ in range(60):
        b = bytes(rng.randint(0, 255) for _ in range(rng.choice([4, 4, 4, 3, 0, 5])))
        if rng.random() < 0.5 and len(b) == 4:
            b = b[:3] + bytes([rng.choice([0xC0, 0x40, 0x80, 0x00]) | rng.randint(0, 0x3F)])
        out.append(C("discread.frames", b.hex()))
    del struct
    return out


# batch

_BATCH7 = {
    "version": 1,
    "disc": {"label": "{{label}}", "standard": "NTSC", "aspect": "4:3", "first_play": "menu:main"},
    "titles": [{"id": "talk", "name": "{{speaker}}", "source": "media/{{video}}", "end_action": "menu:main"}],
    "menus": [{"id": "main", "background": None,
               "texts": [{"text": "MEETING", "x": 80, "y": 80, "size": 40},
                         {"text": "{{speaker}}", "x": 80, "y": 150, "size": 32}],
               "buttons": [{"id": "play", "label": "PLAY", "x": 80, "y": 280, "action": "title:talk"}]}],
}


def _sessions7(rng, clean=False):
    rows = [["name", "label", "speaker", "video"]]
    if clean:
        for j in range(rng.randint(1, 3)):
            rows.append([f"s-{j:02d}", rng.choice([f"LABEL_{j}"] * 30 + ["BROKEN", "BAD"]), rng.choice(["Ada", "Ken"]),
                         rng.choice(["a.mp4", "b.mp4"])])
        return "".join(",".join(r) + "\n" for r in rows)
    if rng.random() < 0.2:
        rows[0] = [rng.choice([" name ", "Name", "name", ""]), "label", " speaker", "video", "extra"][:rng.randint(1, 5)]
    for j in range(rng.randint(0, 4)):
        name = rng.choice([f"s-{j:02d}", f"s-{j:02d}", "S-00", ".hidden", "-x", "", "a b", "ok_1.v2", "日本"])
        row = [name, rng.choice([f"LABEL_{j}", "", "BROKEN", "BAD", "x" * 40]), rng.choice(["Ada", "  Ken  ", ""]),
               rng.choice(["a.mp4", "missing.mp4", "b.mp4"])]
        r = rng.random()
        if r < 0.08:
            row.append("extra")
        elif r < 0.15:
            row = row[:2]
        elif r < 0.2:
            row = ["", "", "", ""]
        rows.append(row)
    text = ""
    for row in rows:
        text += ",".join(f'"{c}"' if ("," in c or rng.random() < 0.1) else c for c in row)
        text += rng.choice(["\n", "\r\n"])
        if rng.random() < 0.05:
            text += "\n"
    r = rng.random()
    if r < 0.05:
        return {"hex": (b"\xef\xbb\xbf" + text.encode()).hex()}
    if r < 0.08:
        return {"hex": (text.encode() + b"\xff\xfe").hex()}
    if r < 0.1:
        return text + '"unclosed'
    if r < 0.12:
        return "name\n"
    if r < 0.14:
        return ""
    return text


def _image7(rng, label, files):
    """The ISO image a build would write and its VIDEO_TS files."""
    img = _iso7(rng, files, label, plain=True)
    if rng.random() < 0.05:
        img += b"x"
    return img


def batch_cases(rng, folder=None):
    """batch (step 7b, §414): session CSVs (UTF-8 with and without a BOM,
    quoted fields, short and long rows, blank rows, missing columns, bad
    bytes), {{column}} filled in, every row planned as a project with its
    problems named, and whole runs with the build, the inspection and the
    image's volume names given by the case: each image read back through
    its ISO 9660 directory and checked file by file, the manifest
    written."""
    folder = _folder("batch", folder)
    out = []
    for k in range(70):
        out.append(C("batch.sessions", _root7(folder, "csv", k), {"s.csv": _sessions7(rng)},
                     rng.choice(["s.csv", "s.csv", "missing.csv"])))
    for _ in range(60):
        value = rng.choice([_BATCH7, "{{name}}", "{{ name }}x{{nope}}", ["{{a}}{{b}}", 5, None, {"k": "{{ a b }}"}],
                            "{{{name}}}", "{{\tname\n}}", "{{}}", "{{ }}", "{{name}", "{{日本}}", "{{name}}{{name}}"])
        row = rng.choice([{"name": "A", "label": "L"}, {}, {"a": "1", "b": "2", "a b": "3"}, {"日本": "x"},
                          {"name": "{{name}}", " ": "S"}])
        out.append(C("batch.fill", value, row))
    for k in range(130):
        template = copy.deepcopy(_BATCH7)
        r = rng.random() if k < 60 or rng.random() < 0.2 else 1.0
        if r < 0.1:
            template["disc"]["format"] = rng.choice(["bluray", "dvd", None, 5])
        elif r < 0.15:
            template["disc"] = rng.choice(["x", {"format": "avchd", "label": "X"}])
        elif r < 0.2:
            template["titles"][0]["source"] = "media/{{nope}}"
        elif r < 0.25:
            template["disc"]["name"] = "{{label}}"
        elif r < 0.3:
            template = rng.choice([[1], "x"])
        files = {"tpl/project.oncemore.json": json.dumps(template), "tpl/media/a.mp4": "a", "tpl/media/b.mp4": "b",
                 "sessions.csv": _sessions7(rng, clean=rng.random() < 0.75)}
        if rng.random() < 0.05:
            files["tpl/project.oncemore.json"] = "{bad json"
        spec = {"broken": ["BROKEN"], "bad": ["BAD"], "names": {}, "builds": {}}
        kind = "plan" if k < 60 else "run"
        if kind == "plan":
            a = rng.random() < 0.8
        else:
            a = [rng.choice(["out", "out/deeper"]), rng.random() < 0.3, rng.random() < 0.7]
            for j in range(5):
                label = f"LABEL_{j}"
                disc = {"VIDEO_TS.IFO": bytes(rng.randint(0, 255) for _ in range(rng.randint(0, 3000))),
                        "VTS_01_0.IFO": bytes(4096)}
                if rng.random() < 0.3:
                    disc["VTS_01_1.VOB"] = bytes(5000)
                written = dict(disc)
                r2 = rng.random()
                if r2 < 0.08:
                    written["VIDEO_TS.IFO"] = written["VIDEO_TS.IFO"] + b"!"
                elif r2 < 0.14:
                    written.pop("VTS_01_0.IFO")
                elif r2 < 0.2:
                    written["VTS_01_0.IFO"] = b"\x01" + written["VTS_01_0.IFO"][1:]
                build = {"disc": {f"VIDEO_TS/{n}": b.hex() for n, b in disc.items()},
                         "image": _image7(rng, label, written).hex(),
                         "warnings": rng.choice([[], ["low bit rate"]])}
                if rng.random() < 0.08:
                    build = {"fail": "ffmpeg failed"}
                elif rng.random() < 0.05:
                    build.pop("image")
                spec["builds"][label] = build
                for name in [f"s-{j:02d}", "S-00", "ok_1.v2"]:
                    spec["names"][name + ".iso"] = rng.choice(
                        [{"udf_volume": label, "udf_logical": label}] * 4
                        + [{"udf_volume": "OTHER", "udf_logical": label}, {"udf_volume": label, "udf_logical": "x"},
                           {"udf_volume": label}])
        out.append(C("batch.case", _root7(folder, "b", k), files, kind, "tpl", "sessions.csv", a, spec,
                     sys.version_info[1]))
    return out


# update

def _release7(rng):
    tag = rng.choice(["v1.7.0", "1.7.0", "v1.6.26", "v1.6.25", "v2", "v1.6.26.1", "vv1.8", "", "v", None, 5,
                      "release-3", "v١.٧", "v" + "9" * 5000])
    version = tag.lstrip("v") if isinstance(tag, str) else "x"
    assets = []
    for name in [f"Oncemore-{version}-AppleSilicon.zip", f"Oncemore-{version}-Intel.zip",
                 f"Oncemore-{version}-arm64.zip", f"Oncemore-{version}-x86_64.zip", "SHA256SUMS", "other.txt"]:
        if rng.random() < 0.6:
            a = {"name": name, "size": rng.choice([100, None, "12"]),
                 "browser_download_url": f"https://github.com/kajisho5/oncemore/releases/download/v1/{name}"}
            if rng.random() < 0.05:
                a.pop("browser_download_url")
            assets.append(a)
    rng.shuffle(assets)
    if rng.random() < 0.05:
        assets.append(rng.choice(["x", None, 3]))
    rel = {"tag_name": tag, "assets": assets, "body": rng.choice(["Notes", None, ""]),
           "html_url": rng.choice(["https://github.com/kajisho5/oncemore/releases/tag/v1", None])}
    r = rng.random()
    if r < 0.05:
        rel["assets"] = rng.choice([None, {}, {"a": 1}, "SHA256SUMS", 5])
    elif r < 0.08:
        rel = rng.choice([[], "x", None, 1])
    elif r < 0.1:
        del rel["tag_name"]
    return rel


_LOCATIONS7 = ["https://objects.githubusercontent.com/a/b?x=1", "https://release-assets.githubusercontent.com/z",
               "/kajisho5/oncemore/x", "../up", "?q=1", "#frag", "//objects.githubusercontent.com/p",
               "https://github.com", "https://evil.example/x", "http://github.com/x", "ftp://github.com/x",
               "javascript:alert(1)", "https://github.com/a b", "https://github.com/é", "HTTPS://GitHub.COM/X",
               "https://api.github.com:443/x", "https://user@github.com/x", "https://[::1]/x", "file:///etc/passwd",
               "", "relative/path", "https://github.com/x;p=1?q#f"]


def _reply7(rng, body, calm=False):
    """A reply, maybe after redirects, maybe failing."""
    replies = []
    for _ in range(rng.choice([0, 0, 0, 1, 1, 2, 5, 11] + [0, 1] * (6 if calm else 0))):
        code = rng.choice([301, 302, 303, 307, 308])
        loc = rng.choice(_LOCATIONS7) if rng.random() < (0.15 if calm else 0.6) else rng.choice(
            ["https://objects.githubusercontent.com/same", "/kajisho5/oncemore/x"])
        replies.append({"status": code, "reason": "Found",
                        "headers": [[rng.choice(["Location", "location", "URI"]), loc]] if rng.random() < 0.95 else [],
                        "body": "6d6f766564"})
    r = rng.random() + (0.08 if calm else 0)
    if r < 0.06:
        replies.append({"error": rng.choice(["timed out", "[Errno 61] Connection refused"])})
    elif r < 0.12 or r > 1.075:
        replies.append({"status": rng.choice([404, 500, 403, 304, 300]), "reason": rng.choice(["Not Found", "Oops", ""]),
                        "headers": [], "body": ""})
    else:
        replies.append({"status": rng.choice([200, 200, 200, 203]), "reason": "OK",
                        "headers": [["Content-Type", "application/json"]], "body": body.hex()})
    return replies


def update_cases(rng, folder=None):
    """update (step 7b, §414): version numbers, addresses (urlsplit and
    the hosts allowed), the Mac's kind, check against releases made up
    (damaged replies, redirects followed, refused and looping, HTTP errors,
    no connection), download with SHA256SUMS (matching, not, missing; the
    zip's progress), every request recorded as the curl command the port
    runs; and the settings of the check at start."""
    import hashlib
    folder = _folder("update", folder)
    out = []
    for v in ["1.6.26", "v1.7.0", "1.6", "1.6.26.9", "2", "", "abc", "1.10.0", "v١.٢.٣", "１.７", "1.6.25-rc2",
              "0x10", "9" * 5000, "1." + "9" * 4300, "1." + "9" * 4301, "v1.6.33", "1 . 7", "1.6.99", "2.0.0", "v2.0.1", "2.1.0"]:
        out.append(C("update.version", v))
    urls = ["https://api.github.com/repos/kajisho5/oncemore/releases/latest", "https://github.com/x",
            "HTTPS://GITHUB.COM/x", "https://GitHub.com:443/x", "http://github.com/x", "https://github.com.evil/x",
            "https://github.com@evil.com/", "https://evil.com@github.com/", "https://evil.com#@github.com/",
            "https://[::1]/x", "https://[1.2.3.4]/", "https://[v1.x]/", "https://[zz]/", "https://[::1/",
            "https://a]b/", "https://x@[::1]:80/", "https://[::1]x/", "https://[fe80::1%25eth0]/",
            "https://[::ffff:1.2.3.4]/", "https://[1::2::3]/", "https://ＧＩＴＨＵＢ.com/", "https://github.com\u2100/",
            "https://github.com%2F/", "  https://github.com/", "\thttps://git\nhub.com/", "https:github.com",
            "//github.com/", "github.com", "", "https://github.com.", "https://api.github.com:bad/",
            "https://objects.githubusercontent.com/a?b#c", "1https://github.com/", "h+t.t-p://github.com/",
            "https://release-assets.githubusercontent.com", "https://:443", "https://user:pw@api.github.com/",
            "https://[v1.]/"]
    # (not "https://[V1.x]/": Python 3.13 takes a capital V as IPvFuture, 3.11 and 3.12 do not; the port is 3.13's)
    for u in urls:
        out.append(C("update.url", u))
    for m in [None, "arm64", "x86_64", "aarch64", "ARM64", "ppc", "", "X86_64"]:
        out.append(C("update.mac_kind", m))
    for _ in range(150):
        rel = _release7(rng)
        body = json.dumps(rel).encode()
        r = rng.random()
        if r < 0.05:
            body = b"not json"
        elif r < 0.08:
            body = b"\xff\xfe" + json.dumps(rel).encode("utf-16-le")
        elif r < 0.1:
            body = b"\xef\xbb\xbf" + body
        elif r < 0.12:
            body = b'{"tag_name": "\xff"}'
        elif r < 0.14:
            body = b""
        out.append(C("update.check", _reply7(rng, body), rng.choice([None, "arm64", "x86_64", "ppc"]),
                     sys.version_info[1]))
    for k in range(110):
        zipdata = bytes(rng.getrandbits(8) for _ in range(rng.choice([0, 10, 70000, 140000])))
        name = rng.choice(["Oncemore-1.7.0-AppleSilicon.zip", "Oncemore-1.7.0-Intel.zip"])
        digest = hashlib.sha256(zipdata).hexdigest()
        lines = [f"{digest if rng.random() < 0.85 else 'f' * 64}  {rng.choice([name, '*' + name])}",
                 f"{'0' * 64}  other.zip"]
        r = rng.random()
        if r < 0.05:
            lines = ["nothing here"]
        elif r < 0.1:
            lines[0] = f"{digest.upper()} {name}"
        elif r < 0.13:
            lines[0] = f"{digest[:-1]}  {name}"
        elif r < 0.16:
            lines[0] = f"{digest}  {name}  extra"
        rng.shuffle(lines)
        sums = rng.choice(["\n", "\r\n"]).join(lines).encode()
        if rng.random() < 0.05:
            sums += b"\xff"
        asset = {"name": name, "size": rng.choice([len(zipdata), None, 0, "7"]),
                 "url": rng.choice(["https://github.com/kajisho5/oncemore/releases/download/v1.7.0/" + name] * 12
                                   + ["http://github.com/x.zip", "https://evil.example/x.zip"]),
                 "sums": rng.choice(["https://github.com/kajisho5/oncemore/releases/download/v1.7.0/SHA256SUMS"] * 20
                                    + [None, "", "https://evil.example/SHA256SUMS"])}
        replies = _reply7(rng, sums, calm=True)
        zr = _reply7(rng, zipdata, calm=True)
        if zr[-1].get("status") in (200, 203):
            zr[-1]["headers"] = rng.choice([[], [["Content-Length", str(len(zipdata))]], [["Content-Length", "x"]],
                                            [["content-length", " 12 "]], [["Content-Length", ""]]])
        replies += zr
        files = {"home": None}
        if rng.random() < 0.5:
            files["home/Downloads"] = None
        if rng.random() < 0.3:
            files[f"home/Downloads/{name}"] = "old"
            if rng.random() < 0.5:
                files[f"home/Downloads/{name[:-4]}-2.zip"] = "older"
        if rng.random() < 0.2:
            files["dl"] = None
        out.append(C("update.download", _root7(folder, "d", k), files, asset, rng.choice([None, None, "", "dl", "nodir"]),
                     replies))
    for _ in range(120):
        data = {}
        for key, vals in [("update_at_start", [True, False, None, 1, "yes"]),
                          ("update_last_check", [1_700_000_000.5, 1_700_000_000, 0, -5, True, "x", None,
                                                 10 ** 400, 1e308, 2_000_000_000]),
                          ("update_skip", ["1.7.0", "1.7", "1", "1.7.0.1", "v1.7", "١.٧", "", None, 5, "1..2"]),
                          ("other", ["kept"])]:
            if rng.random() < 0.6:
                data[key] = rng.choice(vals)
        ops = []
        for _ in range(rng.randint(1, 6)):
            op = rng.choice(["env", "at_start", "set_at_start", "last_check", "due", "note", "skipped",
                             "set_skipped", "start"])
            now = rng.choice([1_700_000_000, 1_700_050_000.25, 1_700_086_400, 1_699_999_000, 0])
            ops.append({"set_at_start": [op, rng.choice([True, False, None, 1, "true"])],
                        "due": [op, now], "note": [op, now],
                        "set_skipped": [op, rng.choice(["1.8.0", "2", None, "1.8.0.0", "x", 3, "٣.٤"])],
                        "start": [op, rng.random() < 0.2, now]}.get(op, [op]))
        out.append(C("update.settings", data, rng.choice([None, "1", "0", " 1 ", "", "yes", "\u30001"]), ops))
    return out


# -- step 7c (DECISIONS §415): the library crates, on the calls oncemore makes

def libs_cases(rng, folder=None):
    """The library calls of the test discs and the sample project built as
    DVD and Blu-ray (recorded; tests/rust_parity_libs.py), cases made from
    them (refused ones among them), captions, the Blu-ray navigation of the
    build's projects and their DVD command texts compiled. Needs ffmpeg."""
    import shutil
    import tempfile
    from tests import rust_parity_libs as libs
    out = []
    # (without a folder, as bench.py asks: one left in the temporary folder)
    roots = libs.record_builds(folder or tempfile.mkdtemp(prefix="oncemore-libs-"))
    for root in roots:
        recorded, _ = libs.recorded(root)
        out += recorded + libs.more_cases(root, recorded, rng)
    out += libs.caption_cases(roots[0], rng, shutil.which("ffmpeg"))
    out += libs.navigation_cases(_projects(rng, 150))
    out += [C("libs.vtskit.disc", data, facts) for data, facts in _projects(rng, 150, ("menus",))]
    return out


MODULES = {
    "errors": errors_cases,
    "uops": uops_cases,
    "navigation": navigation_cases,
    "schemalite": schemalite_cases,
    "navscript": navscript_cases,
    "project": project_cases,
    "typeset": typeset_cases,
    "build": build_cases,
    "author": author_cases,
    "simulate": simulate_cases,
    "graph": graph_cases,
    "json": json_cases,
    "request": request_cases,
    "pulldown": pulldown_cases,
    "templates": templates_cases,
    "encodepresets": encodepresets_cases,
    "presets": presets_cases,
    "chapterfile": chapterfile_cases,
    "layerbreak": layerbreak_cases,
    "space": space_cases,
    "zlib": zlib_cases,
    "xml": xml_cases,
    "namelist": namelist_cases,
    "presetlib": presetlib_cases,
    "projectfile": projectfile_cases,
    "iso": iso_cases,
    "png4": png4_cases,
    "fontcheck": fontcheck_cases,
    "fontfaces": fontfaces_cases,
    "psd": psd_cases,
    "splitdisc": splitdisc_cases,
    "report": report_cases,
    "scenes": scenes_cases,
    "soundlevels": soundlevels_cases,
    "avchd": avchd_cases,
    "isomake": isomake_cases,
    "clips": clips_cases,
    "slideshow": slideshow_cases,
    "videots": videots_cases,
    "titlebuttons": titlebuttons_cases,
    "linkfx": linkfx_cases,
    "bdmenu": bdmenu_cases,
    "convertmenu": convertmenu_cases,
    "printables": printables_cases,
    "psdmenu": psdmenu_cases,
    # step 7b (DECISIONS §414)
    "usertemplates": usertemplates_cases,
    "userstyles": userstyles_cases,
    "discimage": discimage_cases,
    "discread": discread_cases,
    "batch": batch_cases,
    "update": update_cases,
    # step 7c (DECISIONS §415): the library crates
    "libs": libs_cases,
    # step 7e: the command line (DECISIONS §417)
    "cli": lambda rng, folder=None: __import__("tests.rust_parity_cmdline", fromlist=["x"]).cli_cases(rng, folder),
}


# step 7a (DECISIONS §413): tools, settings, captions, encode, later, contract, silencechapters
from tests import rust_parity_cases7a as _c7a  # noqa: E402

MODULES.update({"tools": _c7a.tools_cases, "settings": _c7a.settings_cases, "captions": _c7a.captions_cases,
                "encode": _c7a.encode_cases, "later": _c7a.later_cases, "contract": _c7a.contract_cases,
                "silencechapters": _c7a.silencechapters_cases})
# step 8c (DECISIONS §421): web, scaffold, testdisc, projecttemplates, clipboard, buildqueue
from tests import rust_parity_cases8c as _c8c  # noqa: E402

MODULES.update({"web": _c8c.web_cases, "scaffold": _c8c.scaffold_cases, "testdisc": _c8c.testdisc_cases,
                "projecttemplates": _c8c.projecttemplates_cases, "clipboard": _c8c.clipboard_cases,
                "buildqueue": _c8c.buildqueue_cases})

# step 8a (DECISIONS §419): the menu renderer
from tests import rust_parity_cases8a as _c8a  # noqa: E402

MODULES.update({"menu": _c8a.menu_cases})

# step 8b (DECISIONS §420): bluray and burn
from tests import rust_parity_cases8b as _c8b  # noqa: E402

MODULES.update({"bluray": _c8b.bluray_cases, "burn": _c8b.burn_cases})


def cases(module, seed=393):
    return MODULES[module](random.Random(f"{module}-{seed}"))


# step 8f (DECISIONS §423): the library hooks and the build
from tests import rust_parity_cases8f as _c8f  # noqa: E402

MODULES.update({"build8f": _c8f.cases})

# step 9b (DECISIONS §429): the Blu-ray build and split-disc
from tests import rust_parity_cases9b as _c9b  # noqa: E402

MODULES.update({"build9b": _c9b.cases})
