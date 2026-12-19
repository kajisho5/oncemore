//! The server's jobs (gui/server.py's Job, JobReporter, App.start_job and
//! the queue, DECISIONS §188, §232, §236, §237): one job at a time (burns
//! on different writers at once), the events each has said, its clock that
//! stops while it is paused, the estimate of the time left, and the queue of
//! builds. macOS is kept awake while a job runs (caffeinate, §187).
//!
//! No kind of job is ported yet (build, transcode, slideshows and burn need
//! encode, build and burn): the registry, its endpoints and its rules are
//! here, and a job is run by `App::start_job` with the work given.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use crate::json::Json;
use crate::report::Eta;

/// tools.CancelToken: cancelled, paused (with its time kept apart), and
/// unpausable while a step that may not stop runs.
pub struct CancelToken {
    pub cancelled: AtomicBool,
    state: Mutex<PauseState>,
    origin: Instant,
}

#[derive(Default)]
struct PauseState {
    paused_at: Option<f64>,
    paused_total: f64,
    unpausable: u32,
}

impl Default for CancelToken {
    fn default() -> Self {
        Self::new()
    }
}

impl CancelToken {
    pub fn new() -> CancelToken {
        CancelToken {
            cancelled: AtomicBool::new(false),
            state: Mutex::new(PauseState::default()),
            origin: Instant::now(),
        }
    }

    /// time.monotonic() as this token counts it
    pub fn monotonic(&self) -> f64 {
        self.origin.elapsed().as_secs_f64()
    }

    pub fn is_cancelled(&self) -> bool {
        self.cancelled.load(Ordering::SeqCst)
    }

    pub fn paused(&self) -> bool {
        self.state.lock().unwrap().paused_at.is_some()
    }

    pub fn pausable(&self) -> bool {
        self.state.lock().unwrap().unpausable == 0
    }

    /// the clock with the time paused taken off
    pub fn clock(&self, now: f64) -> f64 {
        let s = self.state.lock().unwrap();
        let held = s.paused_at.map_or(0.0, |at| now - at);
        now - s.paused_total - held
    }

    pub fn cancel(&self) {
        self.cancelled.store(true, Ordering::SeqCst);
        let mut s = self.state.lock().unwrap();
        if let Some(at) = s.paused_at.take() {
            s.paused_total += self.origin.elapsed().as_secs_f64() - at;
        }
    }

    pub fn pause(&self) -> bool {
        let mut s = self.state.lock().unwrap();
        if self.is_cancelled() || s.unpausable > 0 {
            return false;
        }
        if s.paused_at.is_none() {
            s.paused_at = Some(self.origin.elapsed().as_secs_f64());
        }
        true
    }

    pub fn resume(&self) {
        let mut s = self.state.lock().unwrap();
        if let Some(at) = s.paused_at.take() {
            s.paused_total += self.origin.elapsed().as_secs_f64() - at;
        }
    }
}

/// A job's reporter: the events, the weights of its work and the estimate.
#[derive(Default)]
pub struct Events {
    pub events: Vec<Json>,
    pub eta: Eta,
    weights: Option<(Json, Vec<(String, f64)>)>,
    fractions: Vec<(String, f64)>,
}

impl Events {
    /// JobReporter._emit: the event with its time, and the estimate moved
    pub fn emit(&mut self, mut obj: Vec<(String, Json)>, now: f64) {
        crate::json::set(
            &mut obj,
            "time",
            Json::Float(crate::py::round_to(super::sys::now(), 3)),
        );
        let ev = Json::Obj(obj);
        self.estimate(&ev, now);
        self.events.push(ev);
    }

    fn estimate(&mut self, obj: &Json, now: f64) {
        let event = obj.get("event").and_then(Json::as_str).unwrap_or("");
        if event == "work" {
            let items = match obj.get("items") {
                Some(Json::Obj(items)) => items.iter().map(|(k, v)| (k.clone(), v.f())).collect(),
                _ => vec![],
            };
            self.weights = Some((obj.get("step").cloned().unwrap_or(Json::Null), items));
            return;
        }
        if event != "progress" {
            return;
        }
        let fraction = obj.get("fraction").map_or(0.0, Json::f);
        let done = if let Some((step, w)) = &self.weights {
            let total: f64 = w.iter().map(|(_, n)| n).sum();
            let item = obj.get("item").and_then(Json::as_str);
            let Some(item) = item.filter(|i| w.iter().any(|(k, _)| k == i)) else {
                return;
            };
            if obj.get("step") != Some(step) || total <= 0.0 {
                return;
            }
            match self.fractions.iter_mut().find(|(k, _)| k == item) {
                Some(e) => e.1 = fraction,
                None => self.fractions.push((item.to_string(), fraction)),
            }
            w.iter()
                .map(|(k, n)| n * self.fractions.iter().find(|(f, _)| f == k).map_or(0.0, |x| x.1))
                .sum::<f64>()
                / total
        } else if obj.get("step").and_then(Json::as_str) == Some("burn") {
            fraction
        } else {
            return;
        };
        self.eta.update(now, done);
    }
}

/// gui/server.py's Job
pub struct Job {
    pub id: String,
    pub kind: String,
    pub token: CancelToken,
    pub reporter: Mutex<Events>,
    pub done: AtomicBool,
    pub out: Mutex<JobEnd>,
    pub started: f64,
    pub path: Option<String>,
    pub device: Option<String>,
    pub queue: Option<String>,
    pub run: Mutex<Vec<(String, Json)>>,
}

#[derive(Default)]
pub struct JobEnd {
    pub ok: Option<bool>,
    pub cancelled: bool,
    pub ended: Option<f64>,
}

impl Job {
    pub fn new(id: String, kind: &str) -> Job {
        let token = CancelToken::new();
        let started = token.monotonic();
        Job {
            id,
            kind: kind.to_string(),
            token,
            reporter: Mutex::new(Events::default()),
            done: AtomicBool::new(false),
            out: Mutex::new(JobEnd::default()),
            started,
            path: None,
            device: None,
            queue: None,
            run: Mutex::new(vec![]),
        }
    }

    pub fn is_done(&self) -> bool {
        self.done.load(Ordering::SeqCst)
    }

    /// JobReporter.remaining()
    pub fn remaining(&self) -> Option<f64> {
        let now = self.token.clock(self.token.monotonic());
        self.reporter.lock().unwrap().eta.remaining(now)
    }

    /// An event of the job (as Reporter's methods make them)
    pub fn emit(&self, obj: Vec<(String, Json)>) {
        let now = self.token.clock(self.token.monotonic());
        self.reporter.lock().unwrap().emit(obj, now);
    }

    /// api_job's answer
    pub fn state(&self, since: usize) -> Json {
        let (events, total) = {
            let r = self.reporter.lock().unwrap();
            (
                r.events.iter().skip(since).cloned().collect::<Vec<_>>(),
                r.events.len(),
            )
        };
        let done = self.is_done();
        let end = self.out.lock().unwrap();
        let left = if done { None } else { self.remaining() };
        let now = end.ended.unwrap_or_else(|| self.token.monotonic());
        let elapsed = crate::py::round_to(self.token.clock(now) - self.started, 1);
        let o = |v: Option<bool>| v.map_or(Json::Null, Json::Bool);
        Json::Obj(vec![
            ("job".into(), Json::str(&self.id)),
            ("kind".into(), Json::str(&self.kind)),
            ("done".into(), Json::Bool(done)),
            ("ok".into(), o(end.ok)),
            ("events".into(), Json::Arr(events)),
            ("next".into(), Json::Int(total as i64)),
            ("elapsed".into(), Json::Float(elapsed)),
            (
                "remaining".into(),
                left.map_or(Json::Null, |l| crate::py::round(l).unwrap_or(Json::Null)),
            ),
            ("paused".into(), Json::Bool(self.token.paused() && !done)),
            (
                "pausable".into(),
                Json::Bool(self.kind != "burn_image" && self.token.pausable()),
            ),
            (
                "cancelling".into(),
                Json::Bool(self.token.is_cancelled() && !done),
            ),
            ("cancelled".into(), Json::Bool(end.cancelled)),
        ])
    }
}

/// The jobs, the queue and what can be stopped by its stop_id.
#[derive(Default)]
pub struct Jobs {
    /// in the order they started
    pub jobs: Vec<Arc<Job>>,
    pub queue: Vec<Vec<(String, Json)>>,
    /// the names dialog's readings, scene detections, exact previews and
    /// checks, by the page's id for each (§204, §289)
    pub plans: Vec<(String, Arc<CancelToken>)>,
    /// stops that came before what they stop (§385)
    pub early_stops: Vec<(String, f64)>,
}

pub const JOBS_KEPT: usize = 20;
pub const QUEUE_MAX: usize = 100;
pub const EARLY_STOP_KEEP: f64 = 60.0;
pub const EARLY_STOPS_MAX: usize = 1000;

impl Jobs {
    pub fn get(&self, id: &str) -> Option<Arc<Job>> {
        self.jobs.iter().find(|j| j.id == id).cloned()
    }

    pub fn running(&self) -> Option<Arc<Job>> {
        self.jobs.iter().find(|j| !j.is_done()).cloned()
    }

    pub fn running_all(&self) -> Vec<Arc<Job>> {
        self.jobs.iter().filter(|j| !j.is_done()).cloned().collect()
    }
}

/// busy(kind): the refusal of a job while another runs, naming it (§198)
pub fn busy(kind: &str) -> (String, String) {
    let (m, c) = match kind {
        "transcode" => ("a transcode is already running", "busy_transcode"),
        "slideshows" => ("slideshows are being rendered", "busy_slideshows"),
        "burn_image" => ("a burn is already running", "busy_burn"),
        "disc" => ("a build and burn is already running", "busy_build_burn"),
        _ => ("a build is already running", "busy"),
    };
    (m.into(), c.into())
}

/// keep_awake(): on macOS, `caffeinate -i -w <this process>` while a job
/// runs (it also ends with the server); nothing elsewhere.
pub fn keep_awake() -> Option<std::process::Child> {
    if !cfg!(target_os = "macos") {
        return None;
    }
    let exe = super::sys::which("caffeinate").unwrap_or_else(|| "/usr/bin/caffeinate".into());
    std::process::Command::new(exe)
        .args(["-i", "-w", &std::process::id().to_string()])
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .spawn()
        .ok()
}

/// awake_while(fn): fn run with keep_awake() held around it
pub fn awake_while(f: impl FnOnce()) {
    struct Awake(Option<std::process::Child>);
    impl Drop for Awake {
        fn drop(&mut self) {
            if let Some(c) = &mut self.0 {
                // (terminate(): SIGTERM; the child is waited for so it is no zombie)
                let _ = std::process::Command::new("kill")
                    .arg(c.id().to_string())
                    .status();
                let _ = c.wait();
            }
        }
    }
    let _awake = Awake(keep_awake());
    f();
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pausing_stops_the_clock() {
        let t = CancelToken::new();
        assert!(t.pause());
        assert!(t.paused());
        let at = t.monotonic();
        assert!((t.clock(at + 10.0) - t.clock(at)).abs() < 1e-9);
        t.resume();
        assert!(!t.paused());
        t.cancel();
        assert!(!t.pause());
    }

    #[test]
    fn estimate_from_weighted_work() {
        let mut e = Events::default();
        let ev = |pairs: Vec<(&str, Json)>| pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect();
        e.emit(
            ev(vec![
                ("event", Json::str("work")),
                ("step", Json::str("encode")),
                (
                    "items",
                    Json::Obj(vec![("a".into(), Json::Int(30)), ("b".into(), Json::Int(10))]),
                ),
            ]),
            0.0,
        );
        for (t, f) in [(1.0, 0.0), (30.0, 0.5)] {
            e.emit(
                ev(vec![
                    ("event", Json::str("progress")),
                    ("step", Json::str("encode")),
                    ("fraction", Json::Float(f)),
                    ("item", Json::str("a")),
                ]),
                t,
            );
        }
        // (half of a, 30 of 40 weighted: 37.5% done in 29 s)
        let left = e.eta.remaining(30.0).unwrap();
        assert!((left - 29.0 * 0.625 / 0.375).abs() < 1e-6, "{left}");
        assert_eq!(e.events.len(), 3);
    }

    #[test]
    fn awake_runs_the_work() {
        let mut ran = false;
        awake_while(|| ran = true);
        assert!(ran);
    }
}
