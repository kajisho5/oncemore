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
           "t1:1-3", "x:1"]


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
                        "chapter:t1:x" * 3, "chapter:t1:12345", "chapter:t1:abcde"]:
        out.append(C("project.parse_action", s))
    for mid in ["main", "chapters_t1_1", "", "メニュー"]:
        for n in [1, 2, 10, 1.0, 2.0, True, 0, -1]:
            out.append(C("project.page_id", mid, n))
    for fmt in ["dvd", "bluray", "avchd", "web", ""]:
        out.append(C("project.limits", fmt))
    schema = _load("oncemore", "project.schema.json")
    out.append(C("project.input_limits", PROJECT_SCHEMA))
    for change in [("titles", 5), ("audio_tracks", 4), ("audio_tracks", 100), ("chapters", 50),
                   ("chapters", 5000.5), ("titles", 99), ("menu_buttons", 3)]:
        s = copy.deepcopy(schema)
        where = {"titles": s["properties"]["titles"], "audio_tracks": s["$defs"]["title"]["properties"]["audio_tracks"],
                 "chapters": s["$defs"]["title"]["properties"]["chapters"],
                 "menu_buttons": s["$defs"]["menu"]["properties"]["buttons"]}[change[0]]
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
    for fmt in ["{n[0]}", "{n.foo}", "{n!x}", "{n:{n:{n}}}", "{n.real:>{n}}", "{n:,c}", "{n.bit_length}"[:0] + "{n:=}"]:
        m = copy.deepcopy(SMALL)
        m["titles"][0]["auto_chapter_menu"]["label_format"] = fmt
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
    for text in ODD + LONG_NAMES + ["Recital 2026 さくら", "Ærøskøbing Łódź", "ﬁve ﬂowers", "  a  b  ",
                                    "a" * 40, "ÅÄÖ åäö", "Straße", "İstanbul ılık", "x🎂y", "🎂", "\t\n",
                                    "SAMPLE_DISC", "sample disc", "a\u3000b\u00a0c", "𠮷野家"]:
        out.append(C("project.normalize_label", text))
        out.append(C("project.disc_name", text))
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
    return out


def author_cases(rng):
    out = _built(rng, "author.commands")
    for v in _variants():
        for facts in (_facts(), _facts(every_file=True, check_files=True)):
            out.append(C("author.commands", v, facts))
    return out


SIM_KEYS = ["up", "down", "left", "right", "enter", "menu", "title", "next", "prev", "play", "end", "timeout",
            "seek", "return"]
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
    # (broken UTF-16: an odd byte at the end, lone surrogates; §405)
    for raw in [b"\xff\xfea\x00b", b"\xff\xfe\x00\xd8a\x00", b"\xfe\xff\xdc\x00\x00a", b"\xff\xfe",
                b"\xfe\xff\x00", b"\xff\xfe\x3d\xd8\x02\xde", b"\xff\xfe\x3d\xd8", b"\xfe\xff\xd8\x3d\xd8\x3d",
                b"\xff\xfe\xff\xfea\x00"]:
        out.append(C("chapterfile.decode", raw.hex()))
    return out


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


def space_cases(rng):
    """space.check on made-up disks: folders that are there or not yet
    (measured at the nearest one above), several on one disk added up, a
    disk that cannot be asked, too little space (refused) and a little
    (warned); gb on amounts around each rounding."""
    out = []
    folders = ["/", "/work", "/work/out", "/work/out/disc", "/media/usb", "/media/usb/build", "/tmp"]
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
}


def cases(module, seed=393):
    return MODULES[module](random.Random(f"{module}-{seed}"))
