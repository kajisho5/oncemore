"""A small JSON Schema validator covering the subset used by
project.schema.json (stdlib only, so no `jsonschema` dependency).

Supported keywords: type, enum, const, properties, required,
additionalProperties, propertyNames, maxProperties, items, minItems, maxItems,
minLength, maxLength, pattern, minimum, maximum, anyOf, oneOf, $ref (local
"#/..." only).
Annotation keywords (description, default, title, $id, $schema, since) are ignored
by `validate`; `newer` reads "since".
"""

import json
import math
import re

# A number a program can hold: JSON puts no limit on an integer's digits, but
# what reads a project keeps a number as a 64-bit floating-point number (or
# a smaller integer), so one beyond its range is refused here, by name, and
# never reaches the code that would turn it into one (DECISIONS §397).
TOO_LARGE = ("too large: a number is at most about 1.8e308 and at least about -1.8e308 "
             "(what a 64-bit floating-point number holds)")


def _fits(n):
    try:
        float(n)
    except OverflowError:
        return False
    return True


class _Long:
    """An integer of more digits than Python reads (sys.get_int_max_str_digits,
    4300 by default): kept as its digits, so the reader can name it."""

    def __init__(self, text):
        self.digits = len(text.lstrip("-"))


def parse_int(text):
    """json.load's parse_int: an integer, or a _Long when it has more digits
    than int() reads (ValueError there, not a JSON error)."""
    try:
        return int(text)
    except ValueError:
        return _Long(text)


def long_numbers(data, path=()):
    """(path, message) of each integer parse_int could not read: a reader
    refuses the file with them and never hands the _Long on."""
    if isinstance(data, _Long):
        return [(_path(path), f"{TOO_LARGE}; this one has {data.digits} digits")]
    if isinstance(data, dict):
        return [x for k, v in data.items() for x in long_numbers(v, path + (k,))]
    if isinstance(data, list):
        return [x for i, v in enumerate(data) for x in long_numbers(v, path + (i,))]
    return []


def loads(text):
    """json.loads with parse_int, and the integers it could not read:
    (data, [(path, message)]). With any, the data is not to be used."""
    data = json.loads(text, parse_int=parse_int)
    return data, long_numbers(data)

_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def _same(a, b):
    """JSON equality: true and 1 are different values (Python's == says not)."""
    return isinstance(a, bool) == isinstance(b, bool) and a == b


def _matches(pattern, text):
    """re.search, but a pattern ending in $ means the end of the string, as in
    JSON Schema (Python's $ also matches before a final newline)."""
    if pattern.endswith("$") and not pattern.endswith("\\$"):
        pattern = pattern[:-1] + r"\Z"
    return re.search(pattern, text) is not None


def _resolve(root, ref):
    if not ref.startswith("#/"):
        raise ValueError(f"unsupported $ref {ref!r}")
    node = root
    for part in ref[2:].split("/"):
        node = node[part.replace("~1", "/").replace("~0", "~")]
    return node


def _path(parts):
    out = ""
    for p in parts:
        out += f"[{p}]" if isinstance(p, int) else (f".{p}" if out else p)
    return out or "(root)"


def validate(instance, schema, root=None, path=()):
    """Return a list of (path, message). Empty list means valid."""
    root = root if root is not None else schema
    errors = []

    if "$ref" in schema:
        errors += validate(instance, _resolve(root, schema["$ref"]), root, path)

    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_TYPES[t](instance) for t in types):
            return errors + [(_path(path), f"expected {' or '.join(types)}, got {_typename(instance)}")]

    if "const" in schema and not _same(instance, schema["const"]):
        errors.append((_path(path), f"must be {schema['const']!r}"))
    if "enum" in schema and not any(_same(instance, e) for e in schema["enum"]):
        errors.append((_path(path), f"must be one of {', '.join(map(repr, schema['enum']))}"))

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append((_path(path), f"must have at least {schema['minLength']} characters"))
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append((_path(path), f"must have at most {schema['maxLength']} characters"))
        if "pattern" in schema and not _matches(schema["pattern"], instance):
            errors.append((_path(path), f"{instance!r} does not match {schema['pattern']}"))

    if _TYPES["number"](instance):
        if isinstance(instance, int) and not _fits(instance):
            # (an integer JSON has no limit on; the machine's numbers do: §397)
            errors.append((_path(path), TOO_LARGE))
            return errors
        if not math.isfinite(instance):
            errors.append((_path(path), "must be a number (not NaN or infinity)"))
            return errors
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append((_path(path), f"must be >= {schema['minimum']}"))
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append((_path(path), f"must be <= {schema['maximum']}"))

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append((_path(path), f"must have at least {schema['minItems']} items"))
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append((_path(path), f"must have at most {schema['maxItems']} items"))
        if "items" in schema:
            for i, item in enumerate(instance):
                errors += validate(item, schema["items"], root, path + (i,))

    if isinstance(instance, dict):
        props = schema.get("properties", {})
        if "maxProperties" in schema and len(instance) > schema["maxProperties"]:
            errors.append((_path(path), f"must have at most {schema['maxProperties']} properties"))
        if "propertyNames" in schema:
            for key in instance:
                for _, msg in validate(key, schema["propertyNames"], root, path):
                    errors.append((_path(path + (key,)), f"name {msg}"))
        for key in schema.get("required", []):
            if key not in instance:
                errors.append((_path(path), f"missing required property {key!r}"))
        for key, value in instance.items():
            if key in props:
                errors += validate(value, props[key], root, path + (key,))
            else:
                extra = schema.get("additionalProperties", True)
                if extra is False:
                    errors.append((_path(path + (key,)), "unknown property"))
                elif isinstance(extra, dict):
                    errors += validate(value, extra, root, path + (key,))

    for kw in ("anyOf", "oneOf"):
        if kw in schema:
            results = [validate(instance, sub, root, path) for sub in schema[kw]]
            ok = sum(1 for r in results if not r)
            if kw == "anyOf" and ok == 0 or kw == "oneOf" and ok != 1:
                # report the branch with the fewest errors: usually the intended one.
                # A branch of the value's own type comes first: an object with
                # a wrong key is told about its keys ("missing required
                # property 'time'"), not that it is not a number (§363)
                here = _path(path)
                typed = [r for r in results
                         if not all(p == here and m.startswith("expected ") for p, m in r)]
                best = min(results, key=len)
                if typed and len(typed) < len(results):
                    errors += min(typed, key=len)
                elif len(schema[kw]) > 1 and all(len(r) == 1 for r in results):
                    errors.append((_path(path), "; or ".join(r[0][1] for r in results)))
                else:
                    errors += best
    return errors


def newer(instance, schema, root=None, path=()):
    """(path, version) of each thing in `instance` that the schema marks with
    "since": a key, or a value of an old key (a branch of anyOf or oneOf). What
    is inside one that is marked is new with it, and is not told again."""
    root = root if root is not None else schema
    if "since" in schema:
        return [(_path(path), schema["since"])]
    out = []
    if "$ref" in schema:
        out += newer(instance, _resolve(root, schema["$ref"]), root, path)
    if isinstance(instance, list) and "items" in schema:
        for i, item in enumerate(instance):
            out += newer(item, schema["items"], root, path + (i,))
    if isinstance(instance, dict):
        props, extra = schema.get("properties", {}), schema.get("additionalProperties")
        for key, value in instance.items():
            sub = props.get(key, extra)
            if isinstance(sub, dict):
                out += newer(value, sub, root, path + (key,))
    for kw in ("anyOf", "oneOf"):
        for sub in schema.get(kw, []):
            if not validate(instance, sub, root, path):
                out += newer(instance, sub, root, path)
    return list(dict.fromkeys(out))


def _typename(v):
    for name in ("null", "boolean", "integer", "number", "string", "array", "object"):
        if _TYPES[name](v):
            return name
    return type(v).__name__
