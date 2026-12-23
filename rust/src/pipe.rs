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

/// A named pipe at `path`, both of its ends open; None where there is none to be had. (Our own end for writing is held
/// until ffmpeg is done: the reader sees the end then, also when ffmpeg never opened the pipe.)
pub fn fifo(path: &str) -> Option<(File, File)> {
    use std::os::unix::fs::OpenOptionsExt;
    let c = std::ffi::CString::new(path).ok()?;
    // SAFETY: a path that ends in 0.
    if unsafe { mkfifo(c.as_ptr(), 0o600) } != 0 {
        return None;
    }
    // (O_NONBLOCK: to open it does not wait for a writer, and with this one open neither of the others waits)
    let nonblock = if cfg!(target_os = "macos") { 0x4 } else { 0x800 };
    let _first = std::fs::OpenOptions::new().read(true).custom_flags(nonblock).open(path).ok()?;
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

/// `encode` run while `func` passes what comes from `read` on to the file `out`; the file is removed when either fails.
pub fn run(read: File, held: File, out: &str, what: &str, func: Through, encode: impl FnOnce() -> Result<()>) -> Result<()> {
    let over = std::sync::atomic::AtomicBool::new(false);
    let job = tools::current_token();
    let (wrote, ran) = std::thread::scope(|sc| {
        let end = &over;
        let writer = sc.spawn(move || {
            tools::cancellable(job, || {
                let mut dst = File::create(out).map_err(|e| pypath::os_error(&e, out))?;
                func(&mut ToTheEnd { from: read, over: end }, &mut dst)
            })
        });
        let ran = encode();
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
        run(read, held, &out, "it", &mut copy, || {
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
        let e = run(read, held, &out, "it", &mut picky, || fails("no such codec")).unwrap_err();
        assert_eq!(e.message, "no such codec");
        assert!(!pyos::lexists(&out));
        // (ours fails first: ffmpeg's broken pipe is the consequence)
        let p = place("c.bin");
        let (read, held) = fifo(&p).unwrap();
        let mut at_once = |_: &mut dyn Read, _: &mut dyn std::io::Write| {
            Err(PyErr { kind: "OSError".into(), message: "No space left on device (os error 28)".into() })
        };
        let e = run(read, held, &out, "it", &mut at_once, || fails("broken pipe")).unwrap_err();
        assert!(e.message.starts_with("the disk is full: it could not write its output"), "{}", e.message);
    }
}
