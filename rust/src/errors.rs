//! Errors as Python raises them: the exception's class name and str(e),
//! which the parity driver prints for both implementations.
//!
//! oncemore.errors itself (issue, coded, the exit codes) is ported here
//! too.

use crate::json::Json;

#[derive(Clone, Debug, PartialEq)]
pub struct PyErr {
    /// the exception's class name ("ValueError", "ScriptError", ...)
    pub kind: String,
    /// str() of the exception
    pub message: String,
}

pub type Result<T> = std::result::Result<T, PyErr>;

pub fn raise<T>(kind: &str, message: impl Into<String>) -> Result<T> {
    Err(PyErr {
        kind: kind.to_string(),
        message: message.into(),
    })
}

pub fn value_error<T>(message: impl Into<String>) -> Result<T> {
    raise("ValueError", message)
}

/// KeyError(key): str() of a KeyError is repr() of its key.
pub fn key_error<T>(key: &Json) -> Result<T> {
    raise("KeyError", key.repr())
}

/// The exit status of each of oncemore's errors (errors.py's exit_code).
pub fn exit_code(class: &str) -> Option<i64> {
    match class {
        "OncemoreError" => Some(1),
        "ProjectError" => Some(2),
        "MissingToolsError" => Some(3),
        "ToolFailedError" => Some(4),
        "DiscFaultsError" => Some(5),
        "Cancelled" => Some(130),
        _ => None,
    }
}

/// errors.issue(path, message, code=None, **params): one problem of a
/// project, {"path", "message"}, with "code" and "params" when it has a
/// code (a code that is empty counts as none, as in Python).
pub fn issue(path: Json, message: Json, code: Json, params: Vec<(String, Json)>) -> Json {
    let mut out = vec![("path".to_string(), path), ("message".to_string(), message)];
    if code.truthy() {
        out.push(("code".to_string(), code));
        out.push(("params".to_string(), Json::Obj(params)));
    }
    Json::Obj(out)
}

/// errors.coded(e): {"code", "params"} of an error that has a code, else {}
/// (params None or empty is {}).
pub fn coded(code: &Json, params: &Json) -> Json {
    if !code.truthy() {
        return Json::Obj(vec![]);
    }
    let params = if params.truthy() {
        params.clone()
    } else {
        Json::Obj(vec![])
    };
    Json::Obj(vec![
        ("code".to_string(), code.clone()),
        ("params".to_string(), params),
    ])
}

/// An OncemoreError (or one of its classes) with what it carries beside its
/// message: "hint", "code", "params", "details", "issues", as JSON after
/// two NULs in the message (the parity driver takes them apart again).
pub fn oncemore<T>(class: &str, message: impl Into<String>, extra: Vec<(&str, Json)>) -> Result<T> {
    let extra = Json::Obj(extra.into_iter().map(|(k, v)| (k.to_string(), v)).collect());
    raise(class, format!("{}\0\0{}", message.into(), crate::json::dumps(&extra)))
}
