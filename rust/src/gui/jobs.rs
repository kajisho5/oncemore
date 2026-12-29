//! The server's jobs (gui/server.py's Job, JobReporter, App.start_job and
//! the queue, DECISIONS §188, §232, §236, §237): one job at a time (burns
//! on different writers at once), the events each has said, its clock that
//! stops while it is paused, the estimate of the time left, and the queue of
//! builds. macOS is kept awake while a job runs (caffeinate, §187).
//!
//! The registry and its rules are here; a job is run by `App::start_job`
//! (gui/work.rs) with the work given (§437).

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use crate::json::Json;
use crate::report::Eta;
use crate::tools::CancelToken;

/// time.monotonic() in this process: seconds since the first ask
pub fn clock() -> f64 {
    static START: std::sync::OnceLock<Instant> = std::sync::OnceLock::new();
    START.get_or_init(Instant::now).elapsed().as_secs_f64()
}

/// tools.CancelToken(low): what stops, pauses or lowers the programs of a
/// job (or of a request that can be stopped)
pub fn token(low: bool) -> Arc<CancelToken> {
    let t = Arc::new(CancelToken::new(low, Box::new(clock)));
    crate::children::job(&t);
    t
}

/// A job's reporter: the events, the weights of its work and the estimate.
#[derive(Default)]
pub struct Events {
    pub events: Vec<Json>,
    pub eta: Eta,
    weights: Option<(Json, Vec<(String, f64)>)>,
    fractions: Vec<(String, f64)>,
    /// the step that tells its own share: `try` or `burn`, each with an estimate of its own
    own: String,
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
        // (the encoding's time left is said no more once it is over: the image and the burn after it are not in it, and
        // a person took its "less than a minute" for the burn's, which takes most of an hour; §534)
        if event == "step" && !crate::contract::as_1_6() {
            let step = obj.get("step").and_then(Json::as_str).unwrap_or("");
            let over = self.weights.as_ref().is_some_and(|(s, w)| {
                s.as_str() != Some(step) && w.iter().all(|(k, _)| self.fractions.iter().any(|(f, x)| f == k && *x >= 1.0))
            });
            if ["try", "burn", "burn_check"].contains(&step) {
                self.own = step.to_string();
                self.eta = Eta::default();
            } else if over && self.own.is_empty() {
                self.eta = Eta::default();
            }
            return;
        }
        if event == "work" {
            let items = match obj.get("items") {
                Some(Json::Obj(items)) => items.iter().map(|(k, v)| (k.clone(), v.f())).collect(),
                _ => vec![],
            };
            if self.weights.is_some() {
                // (a second pass: its own work, its own time)
                self.fractions.clear();
                self.eta = Eta::default();
            }
            self.weights = Some((obj.get("step").cloned().unwrap_or(Json::Null), items));
            return;
        }
        if event != "progress" {
            return;
        }
        let fraction = obj.get("fraction").map_or(0.0, Json::f);
        let step = obj.get("step").and_then(Json::as_str).unwrap_or("");
        if step == "try" || step == "burn_check" || !self.own.is_empty() && step == "burn" {
            if self.own != step {
                self.own = step.to_string();
                self.eta = Eta::default();
            }
            self.eta.update(now, fraction);
            return;
        }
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
    pub token: Arc<CancelToken>,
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
    /// `low`: its programs run at a lower priority (Preferences; §236)
    pub fn new(id: String, kind: &str, low: bool) -> Job {
        // (a burn's writer keeps its priority)
        let token = token(kind != "burn_image" && low);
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
        let now = self.token.clock(None);
        self.reporter.lock().unwrap_or_else(std::sync::PoisonError::into_inner).eta.remaining(now)
    }

    /// An event of the job (as Reporter's methods make them)
    pub fn emit(&self, obj: Vec<(String, Json)>) {
        let now = self.token.clock(None);
        self.reporter.lock().unwrap_or_else(std::sync::PoisonError::into_inner).emit(obj, now);
    }

    /// api_job's answer
    pub fn state(&self, since: usize) -> Json {
        self.state_as(since, || ())
    }

    /// `between`: what may happen in the middle of it
    fn state_as(&self, since: usize, between: impl FnOnce()) -> Json {
        // (asked before the events are read: a job that ends in between has a last one that is not among them; §574)
        let done = self.is_done();
        between();
        let (events, total) = {
            let r = self.reporter.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
            (
                r.events.iter().skip(since).cloned().collect::<Vec<_>>(),
                r.events.len(),
            )
        };
        let end = self.out.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        let left = if done { None } else { self.remaining() };
        let now = end.ended.unwrap_or_else(|| self.token.monotonic());
        let elapsed = crate::py::round_to(self.token.clock(Some(now)) - self.started, 1);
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
                Json::Bool(self.token.cancelled() && !done),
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
    /// Latest slideshow event for each active, watched project check.
    pub check_events: Vec<(String, Json)>,
    /// stops that came before what they stop (§385)
    pub early_stops: Vec<(String, f64)>,
    /// what was measured of each file's sound (§464)
    pub levels: Vec<((String, i64, i128, i64), Json)>,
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
        "try_disc" => ("a disc is being tried", "busy_try"),
        "disc_image" => ("an image of a disc is being made", "busy_disc_image"),
        "import_disc" => ("a disc is being read", "busy_import_disc"),
        "disc" => ("a build and burn is already running", "busy_build_burn"),
        _ => ("a build is already running", "busy"),
    };
    (m.into(), c.into())
}

/// keep_awake(): on macOS, `caffeinate -i -w <this process>` while a job
/// runs (it also ends with the server); nothing elsewhere.
pub fn keep_awake() -> Option<crate::children::Kid> {
    if !cfg!(target_os = "macos") {
        return None;
    }
    let exe = super::sys::which("caffeinate").unwrap_or_else(|| "/usr/bin/caffeinate".into());
    let mut c = std::process::Command::new(exe);
    c.args(["-i", "-w", &std::process::id().to_string()])
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null());
    crate::children::spawn(&mut c).ok()
}

/// awake_while(fn): fn run with keep_awake() held around it
pub fn awake_while(f: impl FnOnce()) {
    struct Awake(Option<crate::children::Kid>);
    impl Drop for Awake {
        fn drop(&mut self) {
            if let Some(c) = &mut self.0 {
                // (terminate(): SIGTERM; the child is waited for so it is no zombie)
                c.terminate();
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

    /// Asked at the moment it ends, a job that is done has said how (§574)
    #[test]
    fn what_is_done_has_its_last_word() {
        let job = Job::new("j".into(), "build", false);
        let ends = || {
            job.emit(vec![("event".into(), Json::str("result"))]);
            job.done.store(true, Ordering::SeqCst);
        };
        for r in [job.state_as(0, ends), job.state(0)] {
            let heard = r.get("next") == Some(&Json::Int(1));
            assert!(heard || r.get("done") == Some(&Json::Bool(false)), "done, without its last event");
        }
    }

    #[test]
    fn pausing_stops_the_clock() {
        let t = token(false);
        assert!(t.pause());
        assert!(t.paused());
        let at = t.monotonic();
        assert!((t.clock(Some(at + 10.0)) - t.clock(Some(at))).abs() < 1e-9);
        t.resume();
        assert!(!t.paused());
        t.cancel();
        assert!(!t.pause());
    }

    #[test]
    fn a_burn_is_not_given_the_encodings_time_left() {
        let ev = |pairs: Vec<(&str, Json)>| pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect::<Vec<_>>();
        let step = |s: &str| ev(vec![("event", Json::str("step")), ("step", Json::str(s))]);
        let far = |s: &str, f: f64| ev(vec![("event", Json::str("progress")), ("step", Json::str(s)), ("fraction", Json::Float(f)), ("item", Json::str("a"))]);
        let mut e = Events::default();
        e.emit(ev(vec![("event", Json::str("work")), ("step", Json::str("encode")), ("items", Json::Obj(vec![("a".into(), Json::Int(30))]))]), 0.0);
        e.emit(step("encode"), 0.0);
        e.emit(far("encode", 0.0), 1.0);
        e.emit(far("encode", 0.5), 100.0);
        assert!(e.eta.remaining(100.0).is_some());
        e.emit(step("menu"), 101.0); // (made while a title is encoded)
        assert!(e.eta.remaining(101.0).is_some());
        e.emit(far("encode", 1.0), 200.0);
        e.emit(step("iso"), 201.0);
        assert_eq!(e.eta.remaining(201.0), None);
        e.emit(step("burn"), 300.0);
        assert_eq!(e.eta.remaining(1500.0), None);
        // (its own, when the writer says how far it is, and that of the reading back)
        e.emit(far("burn", 0.0), 300.0);
        e.emit(far("burn", 0.5), 900.0);
        assert!((500.0..700.0).contains(&e.eta.remaining(900.0).unwrap()));
        e.emit(step("burn_check"), 1500.0);
        assert_eq!(e.eta.remaining(1500.0), None);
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
        // a second pass is timed by itself (§501)
        let fit = |f: f64| ev(vec![("event", Json::str("progress")), ("step", Json::str("fit")), ("fraction", Json::Float(f)), ("item", Json::str("a"))]);
        e.emit(ev(vec![("event", Json::str("work")), ("step", Json::str("fit")), ("items", Json::Obj(vec![("a".into(), Json::Int(30))]))]), 100.0);
        assert_eq!(e.eta.remaining(100.0), None);
        e.emit(fit(0.0), 101.0);
        e.emit(fit(0.5), 121.0);
        assert!((e.eta.remaining(121.0).unwrap() - 20.0).abs() < 1e-6);
    }

    #[test]
    fn awake_runs_the_work() {
        let mut ran = false;
        awake_while(|| ran = true);
        assert!(ran);
    }
}
