"""Exception types. Anything derived from OncemoreError is shown to the user
as a plain message (no traceback).

An error, and each issue of a ProjectError, may carry a `code` and `params`
beside its English message: the app shows the message in its own language
from them (the `err_<code>` strings of app.js; DECISIONS §189). The English
message is what the command line prints, unchanged."""


class OncemoreError(Exception):
    exit_code = 1

    def __init__(self, message, hint=None, details=None, code=None, params=None):
        super().__init__(message)
        self.message = message
        self.hint = hint
        self.details = details or {}
        self.code = code
        self.params = params or {}


class ProjectError(OncemoreError):
    """The project file is invalid. `issues` lists every problem found."""

    exit_code = 2

    def __init__(self, message, issues=None, code=None, params=None):
        super().__init__(message, code=code, params=params)
        self.issues = issues or []


class MissingToolsError(OncemoreError):
    exit_code = 3


class ToolFailedError(OncemoreError):
    """An external program exited with an error."""

    exit_code = 4


class Cancelled(OncemoreError):
    """The person stopped the job (the app's Cancel, Ctrl-C on the command
    line). Its programs are stopped and no half-written output is left in
    place of a finished one (DECISIONS §188)."""

    exit_code = 130


def issue(path, message, code=None, **params):
    """One problem of a project: {"path", "message"}, and its `code` and
    `params` when it has a code."""
    out = {"path": path, "message": message}
    if code:
        out["code"] = code
        out["params"] = params
    return out


def coded(e):
    """The code and params of an error, for JSON: {} when it has no code."""
    code = getattr(e, "code", None)
    return {"code": code, "params": getattr(e, "params", None) or {}} if code else {}
