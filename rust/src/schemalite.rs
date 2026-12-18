//! oncemore.schemalite: the small JSON Schema validator that checks a
//! project against project.schema.json, with the same messages in the same
//! order.
//!
//! Keywords: type, enum, const, properties, required,
//! additionalProperties, propertyNames, maxProperties, items, minItems,
//! maxItems, minLength, maxLength, pattern, minimum, maximum, anyOf, oneOf,
//! $ref (local "#/..." only).

use std::cell::RefCell;
use std::collections::HashMap;

use crate::errors::{key_error, raise, value_error, Result};
use crate::json::{py_eq, Json};
use crate::py;
use crate::regex::Regex;

/// A number a program can hold: JSON puts no limit on an integer's digits,
/// but what reads a project keeps a number as a 64-bit float, so one beyond
/// its range is refused by name (§397).
pub const TOO_LARGE: &str = "too large: a number is at most about 1.8e308 and at least about -1.8e308 \
     (what a 64-bit floating-point number holds)";

#[derive(Clone, Debug)]
enum Part {
    Index(usize),
    Key(String),
}

fn path_text(parts: &[Part]) -> String {
    let mut out = String::new();
    for p in parts {
        match p {
            Part::Index(i) => out.push_str(&format!("[{i}]")),
            Part::Key(k) => {
                if !out.is_empty() {
                    out.push('.');
                }
                out.push_str(k);
            }
        }
    }
    if out.is_empty() {
        "(root)".into()
    } else {
        out
    }
}

fn has_type(t: &str, v: &Json) -> Result<bool> {
    Ok(match t {
        "object" => matches!(v, Json::Obj(_)),
        "array" => matches!(v, Json::Arr(_)),
        "string" => matches!(v, Json::Str(_)),
        "integer" => v.is_int(),
        "number" => v.is_number(),
        "boolean" => matches!(v, Json::Bool(_)),
        "null" => matches!(v, Json::Null),
        _ => return key_error(&Json::str(t)),
    })
}

fn typename(v: &Json) -> &'static str {
    match v {
        Json::Null => "null",
        Json::Bool(_) => "boolean",
        Json::Int(_) | Json::Big(_) => "integer",
        Json::Float(_) => "number",
        Json::Str(_) => "string",
        Json::Arr(_) => "array",
        Json::Obj(_) => "object",
    }
}

/// _same: JSON equality (true and 1 are different values at the top).
fn same(a: &Json, b: &Json) -> bool {
    matches!(a, Json::Bool(_)) == matches!(b, Json::Bool(_)) && py_eq(a, b)
}

thread_local! {
    /// the patterns met so far, compiled once
    static PATTERNS: RefCell<HashMap<String, Regex>> = RefCell::new(HashMap::new());
}

pub struct Validator<'a> {
    root: &'a Json,
}

type Errors = Vec<(String, String)>;

impl<'a> Validator<'a> {
    pub fn new(root: &'a Json) -> Self {
        Validator { root }
    }

    /// _matches: re.search, a pattern's last $ meaning the very end.
    fn matches(&self, pattern: &str, text: &str) -> Result<bool> {
        PATTERNS.with(|cache| {
            let mut cache = cache.borrow_mut();
            if !cache.contains_key(pattern) {
                let p = if pattern.ends_with('$') && !pattern.ends_with("\\$") {
                    format!("{}\\Z", &pattern[..pattern.len() - 1])
                } else {
                    pattern.to_string()
                };
                cache.insert(pattern.to_string(), Regex::new(&p)?);
            }
            Ok(cache[pattern].search(text))
        })
    }

    fn resolve(&self, reference: &str) -> Result<&'a Json> {
        let Some(rest) = reference.strip_prefix("#/") else {
            return value_error(format!("unsupported $ref {}", py::repr_str(reference)));
        };
        let mut node = self.root;
        for part in rest.split('/') {
            let key = part.replace("~1", "/").replace("~0", "~");
            node = match node {
                Json::Obj(_) => match node.get(&key) {
                    Some(n) => n,
                    None => return key_error(&Json::Str(key)),
                },
                _ => return raise("TypeError", "a $ref through something that is not an object"),
            };
        }
        Ok(node)
    }

    /// validate(instance, schema): the (path, message) of every problem.
    pub fn validate(&self, instance: &Json, schema: &'a Json) -> Result<Errors> {
        let mut path = Vec::new();
        self.check(instance, schema, &mut path)
    }

    /// validate(instance, schema, root, path) with `path` of keys.
    pub fn validate_at(&self, instance: &Json, schema: &'a Json, keys: &[&str]) -> Result<Errors> {
        let mut path = keys.iter().map(|k| Part::Key(k.to_string())).collect();
        self.check(instance, schema, &mut path)
    }

    fn check(&self, instance: &Json, schema: &'a Json, path: &mut Vec<Part>) -> Result<Errors> {
        let Json::Obj(_) = schema else {
            return raise(
                "TypeError",
                "a schema that is not an object (not read by this port)",
            );
        };
        let here = path_text(path);
        let mut errors: Errors = Vec::new();

        if let Some(r) = schema.get("$ref") {
            let target = match r {
                Json::Str(s) => self.resolve(s)?,
                _ => return raise("AttributeError", "a $ref that is not a str"),
            };
            errors.extend(self.check(instance, target, path)?);
        }

        if let Some(t) = schema.get("type") {
            let types: Vec<&Json> = match t {
                Json::Arr(items) => items.iter().collect(),
                other => vec![other],
            };
            let mut names = Vec::new();
            let mut any = false;
            for t in &types {
                let Json::Str(name) = t else {
                    return raise("TypeError", "a type that is not a str");
                };
                names.push(name.as_str());
                if has_type(name, instance)? {
                    any = true;
                    break;
                }
            }
            if !any {
                errors.push((
                    here,
                    format!("expected {}, got {}", names.join(" or "), typename(instance)),
                ));
                return Ok(errors);
            }
        }

        if let Some(c) = schema.get("const") {
            if !same(instance, c) {
                errors.push((here.clone(), format!("must be {}", c.repr())));
            }
        }
        if let Some(e) = schema.get("enum") {
            let Json::Arr(options) = e else {
                return raise("TypeError", "an enum that is not a list");
            };
            if !options.iter().any(|o| same(instance, o)) {
                let all: Vec<String> = options.iter().map(Json::repr).collect();
                errors.push((here.clone(), format!("must be one of {}", all.join(", "))));
            }
        }

        if let Json::Str(s) = instance {
            let n = Json::Int(s.chars().count() as i64);
            if let Some(min) = schema.get("minLength") {
                if py::json_lt(&n, min) {
                    errors.push((
                        here.clone(),
                        format!("must have at least {} characters", min.to_str()),
                    ));
                }
            }
            if let Some(max) = schema.get("maxLength") {
                if py::json_lt(max, &n) {
                    errors.push((
                        here.clone(),
                        format!("must have at most {} characters", max.to_str()),
                    ));
                }
            }
            if let Some(Json::Str(p)) = schema.get("pattern") {
                if !self.matches(p, s)? {
                    errors.push((here.clone(), format!("{} does not match {}", py::repr_str(s), p)));
                }
            }
        }

        if instance.is_number() {
            if let Json::Big(_) = instance {
                if py::to_float(instance).is_err() {
                    // (an integer JSON has no limit on; the machine's numbers do: §397)
                    errors.push((here, TOO_LARGE.into()));
                    return Ok(errors);
                }
            }
            if !py::isfinite(instance)? {
                errors.push((here, "must be a number (not NaN or infinity)".into()));
                return Ok(errors);
            }
            if let Some(min) = schema.get("minimum") {
                if py::json_lt(instance, min) {
                    errors.push((here.clone(), format!("must be >= {}", min.to_str())));
                }
            }
            if let Some(max) = schema.get("maximum") {
                if py::json_lt(max, instance) {
                    errors.push((here.clone(), format!("must be <= {}", max.to_str())));
                }
            }
        }

        if let Json::Arr(items) = instance {
            let n = Json::Int(items.len() as i64);
            if let Some(min) = schema.get("minItems") {
                if py::json_lt(&n, min) {
                    errors.push((here.clone(), format!("must have at least {} items", min.to_str())));
                }
            }
            if let Some(max) = schema.get("maxItems") {
                if py::json_lt(max, &n) {
                    errors.push((here.clone(), format!("must have at most {} items", max.to_str())));
                }
            }
            if let Some(sub) = schema.get("items") {
                for (i, item) in items.iter().enumerate() {
                    path.push(Part::Index(i));
                    let r = self.check(item, sub, path);
                    path.pop();
                    errors.extend(r?);
                }
            }
        }

        if let Json::Obj(items) = instance {
            let props = schema.get("properties");
            if let Some(max) = schema.get("maxProperties") {
                if py::json_lt(max, &Json::Int(items.len() as i64)) {
                    errors.push((
                        here.clone(),
                        format!("must have at most {} properties", max.to_str()),
                    ));
                }
            }
            if let Some(names) = schema.get("propertyNames") {
                for (key, _) in items {
                    let found = self.check(&Json::Str(key.clone()), names, path)?;
                    path.push(Part::Key(key.clone()));
                    let at = path_text(path);
                    path.pop();
                    for (_, msg) in found {
                        errors.push((at.clone(), format!("name {msg}")));
                    }
                }
            }
            if let Some(Json::Arr(required)) = schema.get("required") {
                for key in required {
                    let Json::Str(k) = key else { continue };
                    if !instance.has(k) {
                        errors.push((
                            here.clone(),
                            format!("missing required property {}", py::repr_str(k)),
                        ));
                    }
                }
            }
            for (key, value) in items {
                path.push(Part::Key(key.clone()));
                let r = match props.and_then(|p| p.get(key)) {
                    Some(sub) => self.check(value, sub, path),
                    None => match schema.get("additionalProperties") {
                        Some(Json::Bool(false)) => {
                            Ok(vec![(path_text(path), "unknown property".to_string())])
                        }
                        Some(extra @ Json::Obj(_)) => self.check(value, extra, path),
                        _ => Ok(vec![]),
                    },
                };
                path.pop();
                errors.extend(r?);
            }
        }

        for kw in ["anyOf", "oneOf"] {
            let Some(Json::Arr(subs)) = schema.get(kw) else {
                continue;
            };
            let mut results = Vec::with_capacity(subs.len());
            for sub in subs {
                results.push(self.check(instance, sub, path)?);
            }
            let ok = results.iter().filter(|r| r.is_empty()).count();
            if (kw == "anyOf" && ok == 0) || (kw == "oneOf" && ok != 1) {
                // the branch with the fewest errors; one of the value's own
                // type first (§363)
                let typed: Vec<&Errors> = results
                    .iter()
                    .filter(|r| !r.iter().all(|(p, m)| *p == here && m.starts_with("expected ")))
                    .collect();
                let fewest = |rs: &[&Errors]| -> Errors {
                    let mut best = rs[0];
                    for r in rs {
                        if r.len() < best.len() {
                            best = r;
                        }
                    }
                    best.clone()
                };
                if !typed.is_empty() && typed.len() < results.len() {
                    errors.extend(fewest(&typed));
                } else if subs.len() > 1 && results.iter().all(|r| r.len() == 1) {
                    let msgs: Vec<&str> = results.iter().map(|r| r[0].1.as_str()).collect();
                    errors.push((here.clone(), msgs.join("; or ")));
                } else if !results.is_empty() {
                    let all: Vec<&Errors> = results.iter().collect();
                    errors.extend(fewest(&all));
                } else {
                    return value_error("min() arg is an empty sequence");
                }
            }
        }
        Ok(errors)
    }
}

/// schemalite.validate(instance, schema) as a JSON list of [path, message].
pub fn validate(instance: &Json, schema: &Json) -> Result<Json> {
    let v = Validator::new(schema);
    let errors = v.validate(instance, schema)?;
    Ok(Json::Arr(
        errors
            .into_iter()
            .map(|(p, m)| Json::Arr(vec![Json::Str(p), Json::Str(m)]))
            .collect(),
    ))
}
