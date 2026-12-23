//! What ffmpeg writes, changed on its way to the disk (DECISIONS §499): ffmpeg writes to a named pipe, a thread reads
//! it, and only what is kept is written. A Blu-ray title is so on the disk once, and not a second time with its padding
//! in it (the padding of a quiet title can be more than the title).

use std::fs::File;
use std::io::Read;

use crate::encode::Through;
use crate::errors::{PyErr, Result};
use crate::{pypath, pyos, tools};

#[cfg(target_os = "macos")]
type Mode = u16;
#[cfg(not(target_os = "macos"))]
type Mode = u32;

extern "C" {
    fn mkfifo(path: *const std::ffi::c_char, mode: Mode) -> i32;
}

/// The end for reading, opened without waiting for a writer (O_NONBLOCK).
fn at_once(path: &str) -> Option<File> {
    use std::os::unix::fs::OpenOptionsExt;
    let nonblock = if cfg!(target_os = "macos") { 0x4 } else { 0x800 };
    std::fs::OpenOptions::new().read(true).custom_flags(nonblock).open(path).ok()
}

/// A named pipe at `path`, both of its ends open; None where there is none to be had. (Our own end for writing is held
/// until ffmpeg is done: the reader sees the end then, also when ffmpeg never opened the pipe.)
pub fn fifo(path: &str) -> Option<(File, File)> {
    let c = std::ffi::CString::new(path).ok()?;
    // SAFETY: a path that ends in 0.
    if unsafe { mkfifo(c.as_ptr(), 0o600) } != 0 {
        return None;
    }
    // (with this one open neither of the others waits)
    let _first = at_once(path)?;
    let held = std::fs::OpenOptions::new().write(true).open(path).ok()?;
    let read = File::open(path).ok()?;
    Some((read, held))
}

/// Notes when all was read: an error of `func` before that is the cause of ffmpeg's, one after it is a consequence.
struct ToTheEnd<'a> {
    from: File,
    over: &'a std::sync::atomic::AtomicBool,
}

impl Read for ToTheEnd<'_> {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        let n = self.from.read(buf)?;
        if n == 0 && !buf.is_empty() {
            self.over.store(true, std::sync::atomic::Ordering::SeqCst);
        }
        Ok(n)
    }
}

/// ffmpeg let through the pipe at `path` when nobody reads it any more: a program that opens a named pipe to write
/// waits until somebody opens it to read, so one that came after our reader had failed would wait for ever. It is let
/// in, and its first write then fails as it should.
fn let_in(path: &str, ended: &std::sync::atomic::AtomicBool) {
    let ms = std::time::Duration::from_millis;
    while !ended.load(std::sync::atomic::Ordering::SeqCst) {
        let open = at_once(path);
        std::thread::sleep(ms(5));
        drop(open);
        std::thread::sleep(ms(45));
    }
}

/// `encode` run while `func` passes what comes from `read`, our end of the pipe at `path`, on to the file `out`; the
/// file is removed when either fails. (It is made first: where that fails, ffmpeg need not start.)
pub fn run(
    (path, read, held): (&str, File, File),
    out: &str,
    what: &str,
    func: Through,
    encode: impl FnOnce() -> Result<()>,
) -> Result<()> {
    let mut dst = File::create(out).map_err(|e| full(pypath::os_error(&e, out), what))?;
    let over = std::sync::atomic::AtomicBool::new(false);
    let ended = std::sync::atomic::AtomicBool::new(false);
    let job = tools::current_token();
    let (wrote, ran) = std::thread::scope(|sc| {
        let (end, ended) = (&over, &ended);
        let writer = sc.spawn(move || {
            let mut from = ToTheEnd { from: read, over: end };
            let r = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                tools::cancellable(job, || func(&mut from, &mut dst))
            }));
            drop(from);
            if !matches!(r, Ok(Ok(()))) {
                let_in(path, ended);
            }
            r.unwrap_or_else(|p| std::panic::resume_unwind(p))
        });
        let ran = encode();
        ended.store(true, std::sync::atomic::Ordering::SeqCst);
        drop(held);
        let wrote = writer.join().unwrap_or_else(|_| {
            Err(PyErr { kind: "RuntimeError".into(), message: format!("{what}: its output could not be read") })
        });
        (wrote, ran)
    });
    let r = match (wrote, ran) {
        (Ok(()), ran) => ran,
        (Err(_), Err(e)) if e.kind == "Cancelled" || over.load(std::sync::atomic::Ordering::SeqCst) => Err(e),
        (Err(e), _) => Err(full(e, what)),
    };
    if r.is_err() && pyos::lexists(out) {
        let _ = pyos::remove(out);
    }
    r
}

/// A disk that is full is said as when ffmpeg finds it so
fn full(e: PyErr, what: &str) -> PyErr {
    if e.message.contains("No space left on device") || e.message.contains("quota exceeded") {
        return tools::failed(what, "failed", Some("No space left on device"), vec![]);
    }
    e
}

#[cfg(test)]
mod tests {
    use super::*;

    fn copy(r: &mut dyn Read, w: &mut dyn std::io::Write) -> Result<()> {
        std::io::copy(r, w).map(|_| ()).map_err(|e| PyErr { kind: "OSError".into(), message: e.to_string() })
    }

    fn place(name: &str) -> String {
        let d = crate::pyos::mkdtemp("oncemore-pipe-test-").unwrap();
        pypath::join(&d, name)
    }

    #[test]
    fn goes_through_and_leaves_nothing_on_failure() {
        let (p, out) = (place("a.bin"), place("out.bin"));
        let (read, held) = fifo(&p).unwrap();
        run((&p, read, held), &out, "it", &mut copy, || {
            std::fs::write(&p, vec![7u8; 300_000]).unwrap();
            Ok(())
        })
        .unwrap();
        assert_eq!(std::fs::read(&out).unwrap(), vec![7u8; 300_000]);
        let fails = |why: &str| Err(PyErr { kind: "ToolFailedError".into(), message: why.into() });
        // (nobody opened it: the reader still ends, and the cause is what is said)
        let p = place("b.bin");
        let (read, held) = fifo(&p).unwrap();
        let mut picky = |r: &mut dyn Read, w: &mut dyn std::io::Write| {
            copy(r, w)?;
            Err(PyErr { kind: "ValueError".into(), message: "cut short".into() })
        };
        let e = run((&p, read, held), &out, "it", &mut picky, || fails("no such codec")).unwrap_err();
        assert_eq!(e.message, "no such codec");
        assert!(!pyos::lexists(&out));
        // (ours fails first: ffmpeg's broken pipe is the consequence)
        let p = place("c.bin");
        let (read, held) = fifo(&p).unwrap();
        let mut at_once = |_: &mut dyn Read, _: &mut dyn std::io::Write| {
            Err(PyErr { kind: "OSError".into(), message: "No space left on device (os error 28)".into() })
        };
        let e = run((&p, read, held), &out, "it", &mut at_once, || fails("broken pipe")).unwrap_err();
        assert!(e.message.starts_with("the disk is full: it could not write its output"), "{}", e.message);
    }

    /// (Before: a program that opened the pipe after our reader had failed waited for ever, and the build with it.)
    #[test]
    fn a_reader_that_fails_first_holds_nobody() {
        for how in ["fails", "panics"] {
            let (p, out) = (place("d.bin"), place("out.bin"));
            let (read, held) = fifo(&p).unwrap();
            let (tell, told) = std::sync::mpsc::channel();
            std::thread::spawn(move || {
                let gone = std::sync::atomic::AtomicBool::new(false);
                let mut func = |_: &mut dyn Read, _: &mut dyn std::io::Write| {
                    gone.store(true, std::sync::atomic::Ordering::SeqCst);
                    if how == "panics" {
                        panic!("(a panic made on purpose)");
                    }
                    Err(PyErr { kind: "OSError".into(), message: "No space left on device (os error 28)".into() })
                };
                let r = run((&p, read, held), &out, "it", &mut func, || {
                    while !gone.load(std::sync::atomic::Ordering::SeqCst) {
                        std::thread::yield_now();
                    }
                    // (well after our end was closed, as ffmpeg opens its output when it has read its inputs)
                    std::thread::sleep(std::time::Duration::from_millis(100));
                    std::fs::write(&p, vec![7u8; 3_000_000])
                        .map_err(|e| PyErr { kind: "ToolFailedError".into(), message: e.to_string() })
                });
                let _ = tell.send((r.unwrap_err().message, pyos::lexists(&out)));
            });
            let (said, left) = told.recv_timeout(std::time::Duration::from_secs(60)).expect("it waits for ever");
            let cause = if how == "panics" { "it: its output could not be read" } else { "the disk is full: it could not write" };
            assert!(said.starts_with(cause), "{said}");
            assert!(!left);
        }
    }

    #[test]
    fn a_file_that_cannot_be_made_is_said_before_ffmpeg_starts() {
        let p = place("e.bin");
        let (read, held) = fifo(&p).unwrap();
        let out = format!("{p}.no-such-folder/out.bin");
        let e = run((&p, read, held), &out, "it", &mut copy, || panic!("ffmpeg was started")).unwrap_err();
        assert_eq!(e.kind, "FileNotFoundError");
    }
}
