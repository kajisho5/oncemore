//! Every program oncemore starts, and the end of them all (DECISIONS §498).
//!
//! `spawn` and `output` stand for std's: what they start is known here by its process id until it is waited for, so
//! that `end_all` can reach it, whoever started it and whether it runs or is paused. The engine ends in one of these
//! ways, and each comes here: a signal (`on_signals`: the app's Quit sends SIGTERM), the end of the app however it
//! went (`lifeline`), the end of the MCP server's input. A program that opens a window of the system (the browser,
//! the Finder) is the person's, not ours: it is started with std's own Command.

use std::io;
use std::process::{Child, Command, ExitStatus, Output, Stdio};
use std::sync::atomic::{AtomicBool, AtomicI32, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex, MutexGuard, Weak};
use std::time::{Duration, Instant};

use crate::tools::CancelToken;

/// How long a program is given to end by itself, and then the jobs to remove what they had half written. (The app
/// waits a little longer than both before it ends the engine's whole group: main.swift.)
const GRACE: Duration = Duration::from_millis(2000);
const TIDY: Duration = Duration::from_millis(1000);

static LIVE: Mutex<Vec<i32>> = Mutex::new(Vec::new());
static JOBS: Mutex<Vec<Weak<CancelToken>>> = Mutex::new(Vec::new());
static CLOSING: AtomicBool = AtomicBool::new(false);
static MINE: AtomicBool = AtomicBool::new(false);
static WORKING: AtomicUsize = AtomicUsize::new(0);

extern "C" {
    fn kill(pid: i32, sig: i32) -> i32;
    fn setpgid(pid: i32, group: i32) -> i32;
    fn signal(sig: i32, handler: usize) -> usize;
    fn write(fd: i32, bytes: *const std::ffi::c_void, n: usize) -> isize;
}

const TERM: i32 = 15;
const KILL: i32 = 9;
const CONT: i32 = if cfg!(target_os = "macos") { 19 } else { 18 };

fn live() -> MutexGuard<'static, Vec<i32>> {
    LIVE.lock().unwrap_or_else(|e| e.into_inner())
}

/// oncemore is ending: nothing new is started
pub fn closing() -> bool {
    CLOSING.load(Ordering::SeqCst)
}

/// The engine's own input is somebody's words: the app's lifeline (§498), or what an assistant asks (mcp.rs; an ffmpeg
/// reads its input while it works, and a request went there and was never answered; §509). No program is given it.
pub fn input_is_mine() -> bool {
    MINE.load(Ordering::SeqCst)
}

pub fn keep_input() {
    MINE.store(true, Ordering::SeqCst);
}

/// A program that was started, known to `end_all` until it is waited for.
pub struct Kid {
    pub child: Child,
    over: bool,
}

impl Kid {
    fn pid(&self) -> i32 {
        self.child.id() as i32
    }

    /// Child::try_wait. The id leaves the list in the moment in which it is freed, so no signal of ours ever reaches a
    /// program that was given the same number later.
    pub fn try_wait(&mut self) -> io::Result<Option<ExitStatus>> {
        let mut l = live();
        let st = self.child.try_wait()?;
        if st.is_some() && !self.over {
            self.over = true;
            let pid = self.pid();
            if let Some(i) = l.iter().position(|p| *p == pid) {
                l.swap_remove(i);
            }
        }
        Ok(st)
    }

    pub fn wait(&mut self) -> io::Result<ExitStatus> {
        loop {
            if let Some(st) = self.try_wait()? {
                return Ok(st);
            }
            std::thread::sleep(Duration::from_millis(5));
        }
    }

    pub fn kill(&mut self) -> io::Result<()> {
        self.child.kill()
    }

    pub fn terminate(&self) {
        if !self.over {
            // SAFETY: the program was not waited for, so the number is its own.
            unsafe { kill(self.pid(), TERM) };
        }
    }
}

/// Command::spawn, known to `end_all`; refused while oncemore ends.
pub fn spawn(c: &mut Command) -> io::Result<Kid> {
    // (held over the start: what is started before `end_all` looks is in the list)
    let mut l = live();
    if closing() {
        return Err(io::Error::new(io::ErrorKind::Interrupted, "oncemore is closing"));
    }
    let child = c.spawn()?;
    l.push(child.id() as i32);
    Ok(Kid { child, over: false })
}

/// Command::output with nothing to read; its stderr as `c` says it
pub fn output(c: &mut Command) -> io::Result<Output> {
    use std::io::Read;
    let mut kid = spawn(c.stdin(Stdio::null()).stdout(Stdio::piped()))?;
    let mut stdout = vec![];
    if let Some(mut o) = kid.child.stdout.take() {
        o.read_to_end(&mut stdout)?;
    }
    Ok(Output { status: kid.wait()?, stdout, stderr: vec![] })
}

/// A job's controls, cancelled when oncemore ends: its files are removed as when the person stops it (§188)
pub fn job(token: &Arc<CancelToken>) {
    let mut jobs = JOBS.lock().unwrap_or_else(|e| e.into_inner());
    jobs.retain(|t| t.strong_count() > 0);
    jobs.push(Arc::downgrade(token));
}

/// Held while a thread works for a job (tools::cancellable)
pub struct Working(());

impl Working {
    pub fn begin() -> Working {
        WORKING.fetch_add(1, Ordering::SeqCst);
        Working(())
    }
}

impl Drop for Working {
    fn drop(&mut self) {
        WORKING.fetch_sub(1, Ordering::SeqCst);
    }
}

fn send(sig: i32) {
    for pid in live().iter() {
        // SAFETY: a program in the list was not waited for, so the number is its own.
        unsafe { kill(*pid, sig) };
    }
}

fn until(limit: Duration, over: impl Fn() -> bool) -> bool {
    let end = Instant::now() + limit;
    while !over() {
        if Instant::now() >= end {
            return false;
        }
        std::thread::sleep(Duration::from_millis(10));
    }
    true
}

/// Every program ended and every job stopped: SIGTERM, then SIGCONT for one that is paused (in this order, or it
/// would run on for a moment), SIGKILL for what is still there after two seconds; then the jobs have a second to remove
/// what they had half written.
pub fn end_all() {
    CLOSING.store(true, Ordering::SeqCst);
    send(TERM);
    send(CONT);
    let jobs: Vec<_> = JOBS.lock().unwrap_or_else(|e| e.into_inner()).iter().filter_map(Weak::upgrade).collect();
    for t in jobs {
        t.cancel();
    }
    if !until(GRACE, || live().is_empty()) {
        send(KILL);
    }
    until(TIDY, || live().is_empty() && WORKING.load(Ordering::SeqCst) == 0);
}

static WAKE: AtomicI32 = AtomicI32::new(-1);

extern "C" fn came(sig: i32) {
    let b = sig as u8;
    // SAFETY: write may be called in a signal handler; the descriptor stays open for the life of the process.
    unsafe { write(WAKE.load(Ordering::SeqCst), std::ptr::addr_of!(b).cast(), 1) };
}

/// From now on SIGTERM, SIGINT and SIGHUP are given to `then` (on a thread of its own, once) and not to the system. A
/// second one ends the process at once, after a SIGKILL to every program. (SIGHUP stays ignored where it was:
/// `nohup`.)
pub fn on_signals(then: impl FnOnce(i32) + Send + 'static) {
    use std::io::Read;
    use std::os::fd::IntoRawFd;
    let Ok((mut read, write)) = std::os::unix::net::UnixStream::pair() else { return };
    if WAKE.compare_exchange(-1, write.into_raw_fd(), Ordering::SeqCst, Ordering::SeqCst).is_err() {
        return;
    }
    let handler = came as extern "C" fn(i32) as usize;
    // SAFETY: the handler only writes one byte to a socket.
    unsafe {
        signal(TERM, handler);
        signal(2, handler);
        if signal(1, handler) == 1 {
            signal(1, 1);
        }
    }
    std::thread::spawn(move || {
        let mut then = Some(then);
        let mut b = [0u8; 1];
        while read.read_exact(&mut b).is_ok() {
            let sig = b[0] as i32;
            match then.take() {
                Some(f) => {
                    std::thread::spawn(move || f(sig));
                }
                None => {
                    CLOSING.store(true, Ordering::SeqCst);
                    send(KILL);
                    std::process::exit(128 + sig);
                }
            }
        }
    });
}

/// --lifeline: standard input is a pipe the app holds and never writes to. Its end means that the app is gone, however
/// it went (a crash, Force Quit), and the engine ends with everything it runs. The engine also makes itself a group of
/// processes, which its programs are in, so that the app can end them if it is the engine that went.
pub fn lifeline() {
    keep_input();
    // SAFETY: no arguments but this process.
    unsafe { setpgid(0, 0) };
    std::thread::spawn(|| {
        let _ = io::copy(&mut io::stdin().lock(), &mut io::sink());
        end_all();
        std::process::exit(0);
    });
}
