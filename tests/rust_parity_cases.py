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


MODULES = {
    "errors": errors_cases,
    "uops": uops_cases,
    "navigation": navigation_cases,
    "schemalite": schemalite_cases,
    "navscript": navscript_cases,
    "project": project_cases,
    "typeset": typeset_cases,
}


def cases(module, seed=393):
    return MODULES[module](random.Random(f"{module}-{seed}"))
