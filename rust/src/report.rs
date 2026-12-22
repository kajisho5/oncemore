//! oncemore.report: the progress reporter (lines for people on stderr, or
//! JSON Lines on stdout) and the time-left estimate (Eta).
//!
//! The reporter writes into two strings, `out` and `err`, as Python's
//! writes to its streams; whether `err` is a terminal and the clock
//! (time.monotonic) are given by the caller. A stopped job
//! (tools.check_cancelled) is the orchestration's, not ported.

use std::io::Write;

use crate::errors::{raise, Result};
use crate::json::{self, Json};
use crate::py;

pub struct Reporter {
    pub json_mode: bool,
    pub verbose: bool,
    pub out: String,
    pub err: String,
    pub err_tty: bool,
    /// lines written to stdout and stderr as they come (the command line
    /// itself), `out` and `err` left empty (step 10c, DECISIONS §437)
    pub live: bool,
    /// the events given to a job of the app instead of written (step 10c)
    pub sink: Option<Box<dyn FnMut(Vec<(String, Json)>) + Send>>,
    last_progress: Vec<((Json, Json), (f64, f64))>,
}

fn obj(pairs: Vec<(&str, Json)>) -> Vec<(String, Json)> {
    pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect()
}

/// str() of a value as print() and f-strings write it.
fn s(v: &Json) -> String {
    v.to_str()
}

impl Reporter {
    pub fn new(json_mode: bool, verbose: bool, err_tty: bool) -> Reporter {
        Reporter { json_mode, verbose, out: String::new(), err: String::new(), err_tty, live: false, sink: None, last_progress: vec![] }
    }

    fn emit(&mut self, d: Vec<(String, Json)>) {
        if let Some(sink) = self.sink.as_mut() {
            return sink(d);
        }
        let line = json::dumps_with(&Json::Obj(d), false, false) + "\n";
        self.write_out(&line);
    }

    /// Text for stdout: written at once on the command line, else kept.
    pub fn write_out(&mut self, text: &str) {
        if self.live {
            let mut o = std::io::stdout().lock();
            let _ = o.write_all(text.as_bytes()).and_then(|_| o.flush());
        } else {
            self.out.push_str(text);
        }
    }

    /// Text for stderr: written at once on the command line, else kept.
    pub fn write_err(&mut self, text: &str) {
        if self.live {
            let _ = std::io::stderr().lock().write_all(text.as_bytes());
        } else {
            self.err.push_str(text);
        }
    }

    fn eprint(&mut self, text: &str) {
        self.write_err(&format!("{text}\n"));
    }

    /// check_cancelled() of step and progress: a stopped job says no more
    /// (its Cancelled is raised by the next program, or by the job's end)
    fn stopped(&self) -> bool {
        crate::tools::check_cancelled().is_err()
    }

    pub fn info(&mut self, message: &Json) {
        if self.json_mode {
            self.emit(obj(vec![("event", Json::str("log")), ("level", Json::str("info")), ("message", message.clone())]));
        } else {
            self.eprint(&s(message));
        }
    }

    pub fn debug(&mut self, message: &Json) -> Result<()> {
        if !self.verbose {
            return Ok(());
        }
        if self.json_mode {
            self.emit(obj(vec![("event", Json::str("log")), ("level", Json::str("debug")), ("message", message.clone())]));
        } else {
            match message {
                Json::Str(m) => self.eprint(&format!("  {m}")),
                other => {
                    return raise(
                        "TypeError",
                        format!("can only concatenate str (not \"{}\") to str", other.class()),
                    )
                }
            }
        }
        Ok(())
    }

    pub fn warn(&mut self, message: &Json) {
        if self.json_mode {
            self.emit(obj(vec![("event", Json::str("log")), ("level", Json::str("warn")), ("message", message.clone())]));
        } else {
            self.eprint(&format!("warning: {}", s(message)));
        }
    }

    pub fn step(&mut self, step: &Json, message: &Json, item: &Json) {
        if self.stopped() {
            return;
        }
        if self.json_mode {
            let mut d = obj(vec![("event", Json::str("step")), ("step", step.clone()), ("message", message.clone())]);
            if !matches!(item, Json::Null) {
                d.push(("item".into(), item.clone()));
            }
            self.emit(d);
        } else {
            self.eprint(&format!("==> {}", s(message)));
        }
    }

    /// {item: seconds}, rounded to the millisecond (JSON only).
    pub fn work(&mut self, step: &Json, items: &Json) -> Result<()> {
        if self.json_mode && items.truthy() {
            let mut rounded = vec![];
            if let Json::Obj(pairs) = items {
                for (k, v) in pairs {
                    rounded.push((k.clone(), Json::Float(py::round_to(py::float_call(v)?, 3))));
                }
            }
            self.emit(obj(vec![("event", Json::str("work")), ("step", step.clone()), ("items", Json::Obj(rounded))]));
        }
        Ok(())
    }

    pub fn progress(&mut self, now: f64, step: &Json, fraction: f64, item: &Json, detail: &Json) {
        if self.stopped() {
            return;
        }
        let fraction = py::max2(0.0, py::min2(1.0, fraction));
        let key = (step.clone(), item.clone());
        let at = self
            .last_progress
            .iter()
            .position(|((a, b), _)| json::py_eq(a, &key.0) && json::py_eq(b, &key.1));
        if let Some(i) = at {
            let last = self.last_progress[i].1;
            if fraction < 1.0 && now - last.0 < 0.25 {
                return;
            }
            if (last.1 - fraction).abs() < 1e-9 {
                return;
            }
            self.last_progress[i].1 = (now, fraction);
        } else {
            self.last_progress.push((key, (now, fraction)));
        }
        if self.json_mode {
            let mut d = obj(vec![
                ("event", Json::str("progress")),
                ("step", step.clone()),
                ("fraction", Json::Float(py::round_to(fraction, 4))),
            ]);
            if !matches!(item, Json::Null) {
                d.push(("item".into(), item.clone()));
            }
            if detail.truthy() {
                d.push(("detail".into(), detail.clone()));
            }
            self.emit(d);
        } else if self.err_tty {
            let label = if item.truthy() { format!("{} {}", s(step), s(item)) } else { s(step) };
            let end = if fraction >= 1.0 { "\n" } else { "" };
            self.write_err(&format!("\r    {label}: {}%{end}", py::fixed_w(fraction * 100.0, 1, 5)));
        }
    }

    pub fn result(&mut self, data: &Json, human: &Json) -> Result<()> {
        if self.json_mode {
            let mut d = obj(vec![("event", Json::str("result")), ("ok", Json::Bool(true))]);
            match data {
                Json::Obj(pairs) => {
                    for (k, v) in pairs {
                        json::set(&mut d, k, v.clone());
                    }
                }
                other => return raise("TypeError", format!("'{}' object is not iterable", other.class())),
            }
            self.emit(d);
        } else if !matches!(human, Json::Null) {
            self.write_out(&format!("{}\n", s(human)));
        }
        Ok(())
    }

    pub fn error(&mut self, message: &Json, hint: &Json, extra: &[(String, Json)]) -> Result<()> {
        if self.json_mode {
            let mut d = obj(vec![("event", Json::str("error")), ("ok", Json::Bool(false)), ("message", message.clone())]);
            if hint.truthy() {
                d.push(("hint".into(), hint.clone()));
            }
            for (k, v) in extra {
                json::set(&mut d, k, v.clone());
            }
            self.emit(d);
            return Ok(());
        }
        self.eprint(&format!("error: {}", s(message)));
        for (k, v) in extra {
            if k == "issues" {
                for issue in v.as_arr().cloned().unwrap_or_default() {
                    let get = |key: &str| -> Result<Json> {
                        match issue.get(key) {
                            Some(x) => Ok(x.clone()),
                            None => raise("KeyError", py::repr_str(key)),
                        }
                    };
                    let line = if issue.get("path").is_some_and(Json::truthy) {
                        format!("  - {}: {}", s(&get("path")?), s(&get("message")?))
                    } else {
                        format!("  - {}", s(&get("message")?))
                    };
                    self.eprint(&line);
                }
            } else if k == "output" && v.truthy() {
                self.eprint("---- tool output (tail) ----");
                self.eprint(&s(v));
                self.eprint("----------------------------");
            } else if k == "log" && v.truthy() {
                self.eprint(&format!("full log: {}", s(v)));
            }
        }
        if hint.truthy() {
            self.eprint(&s(hint));
        }
        Ok(())
    }
}

/// The time a job has left (report.Eta): nothing until MIN_FRACTION of the
/// work is done or MIN_SECONDS have gone by, then each reading moves the
/// estimate part of the way (SMOOTH), at most MAX_STEP of it at once.
#[derive(Default)]
pub struct Eta {
    pub start: Option<f64>,
    pub value: Option<f64>,
    pub at: Option<f64>,
}

const MIN_FRACTION: f64 = 0.05;
const MIN_SECONDS: f64 = 20.0;
const SMOOTH: f64 = 0.25;
const MAX_STEP: f64 = 0.2;

impl Eta {
    pub fn update(&mut self, now: f64, fraction: f64) {
        let start = match self.start {
            None => {
                self.start = Some(now);
                return;
            }
            Some(s) => s,
        };
        let spent = now - start;
        if fraction <= 0.0 || (fraction < MIN_FRACTION && spent < MIN_SECONDS) {
            return;
        }
        if fraction >= 1.0 {
            self.value = Some(0.0);
            self.at = Some(now);
            return;
        }
        let raw = spent * (1.0 - fraction) / fraction;
        let (value, at) = match (self.value, self.at) {
            (Some(v), Some(a)) => (v, a),
            _ => {
                self.value = Some(raw);
                self.at = Some(now);
                return;
            }
        };
        let guess = py::max2(0.0, value - (now - at));
        let new = guess + SMOOTH * (raw - guess);
        let room = MAX_STEP * py::max2(guess, 30.0);
        self.value = Some(py::min2(guess + room, py::max2(guess - room, new)));
        self.at = Some(now);
    }

    pub fn remaining(&self, now: f64) -> Option<f64> {
        let v = self.value?;
        Some(py::max2(0.0, v - (now - self.at.unwrap_or(0.0))))
    }
}
