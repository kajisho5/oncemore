//! oncemore.space: free disk space checked before a job writes much
//! (DECISIONS §188). The disks are asked through `build::Host`.

use crate::build::{dirname, Host};
use crate::errors::{raise, Result};
use crate::json::Json;

pub const MARGIN: f64 = 0.10;

// (as Python's os.statvfs asks: statvfs on Linux; on macOS statfs, whose
// counts have 64 bits where statvfs's have 32, which overflow at 16 TB)

/// struct statvfs of a 64-bit Linux (bits/statvfs.h): the counts are in
/// f_frsize bytes
#[cfg(all(target_os = "linux", target_pointer_width = "64"))]
#[repr(C)]
struct FsStat {
    f_bsize: u64,
    f_frsize: u64,
    f_blocks: u64,
    f_bfree: u64,
    f_bavail: u64,
    f_files: u64,
    f_ffree: u64,
    f_favail: u64,
    f_fsid: u64,
    f_flag: u64,
    f_namemax: u64,
    f_spare: [i32; 6],
}

/// struct statfs of macOS with 64-bit inodes (sys/mount.h): the counts are
/// in f_bsize bytes
#[cfg(target_os = "macos")]
#[repr(C)]
struct FsStat {
    f_bsize: u32,
    f_iosize: i32,
    f_blocks: u64,
    f_bfree: u64,
    f_bavail: u64,
    f_files: u64,
    f_ffree: u64,
    f_fsid: [i32; 2],
    f_owner: u32,
    f_type: u32,
    f_flags: u32,
    f_fssubtype: u32,
    f_fstypename: [u8; 16],
    f_mntonname: [u8; 1024],
    f_mntfromname: [u8; 1024],
    f_flags_ext: u32,
    f_reserved: [u32; 7],
}

#[cfg(any(all(target_os = "linux", target_pointer_width = "64"), target_os = "macos"))]
extern "C" {
    #[cfg_attr(target_os = "linux", link_name = "statvfs")]
    // (on Intel Macs the plain name is the older struct's, with 32-bit inodes)
    #[cfg_attr(all(target_os = "macos", target_arch = "x86_64"), link_name = "statfs$INODE64")]
    #[cfg_attr(all(target_os = "macos", not(target_arch = "x86_64")), link_name = "statfs")]
    fn fs_stat(path: *const std::ffi::c_char, buf: *mut FsStat) -> std::ffi::c_int;
}

/// shutil.disk_usage(path): (total, used, free) in bytes; None: OSError
#[cfg(any(all(target_os = "linux", target_pointer_width = "64"), target_os = "macos"))]
pub fn disk_usage(path: &str) -> Option<(i64, i64, i64)> {
    let c = std::ffi::CString::new(path).ok()?;
    let mut st = std::mem::MaybeUninit::<FsStat>::zeroed();
    // SAFETY: `st` is the struct the system's headers give this call, and
    // zeros are a value of it
    let st = unsafe {
        if fs_stat(c.as_ptr(), st.as_mut_ptr()) != 0 {
            return None;
        }
        st.assume_init()
    };
    #[cfg(target_os = "linux")]
    let block = st.f_frsize as i128;
    #[cfg(target_os = "macos")]
    let block = st.f_bsize as i128;
    let bytes = |blocks: i128| i64::try_from(blocks * block).unwrap_or(i64::MAX);
    let (all, free) = (st.f_blocks as i128, st.f_bfree as i128);
    Some((bytes(all), bytes(all - free), bytes(st.f_bavail as i128)))
}

/// (another system: not known, and the check is left out)
#[cfg(not(any(all(target_os = "linux", target_pointer_width = "64"), target_os = "macos")))]
pub fn disk_usage(_path: &str) -> Option<(i64, i64, i64)> {
    None
}

/// shutil.disk_usage(path).free. $ONCEMORE_TEST_FREE_SPACE, a number of
/// bytes, answers in its place: the parity tests' full disk.
pub fn free(path: &str) -> Option<i64> {
    // ("@file": the number is in the file, for a disk that fills while something runs)
    let told = std::env::var("ONCEMORE_TEST_FREE_SPACE").ok();
    let told = told.and_then(|v| v.strip_prefix('@').map_or(Some(v.clone()), |f| std::fs::read_to_string(f).ok()));
    if let Some(n) = told.and_then(|v| v.trim().parse().ok()) {
        return Some(n);
    }
    disk_usage(path).map(|x| x.2)
}

/// check([(folder, n, what)]) of this computer, with no reporter
pub fn check_here(folder: &str, n: i64, what: &str) -> Result<()> {
    check(&[(folder.to_string(), Json::Int(n), what.to_string())], &crate::build::Disk, &mut vec![]).map(|_| ())
}

/// One title of a disc, as far as the room it takes goes
pub struct TitleRoom {
    /// what it takes on the disc, at the most
    pub bytes: i64,
    /// its other angles, each of about that size
    pub angles: i64,
    /// it is in the media cache
    pub cached: bool,
    /// it is made, copies and all: it takes no more
    pub done: bool,
    /// the copies of it that the build makes in its work folder (a DVD's subtitles and buttons are put in one)
    pub copies: i64,
}

/// What a build needs room for, kept while it runs: asked again after each title (§499)
pub struct Room {
    pub titles: Vec<TitleRoom>,
    /// the whole disc
    pub disc: i64,
    /// `needs`' own two
    pub linked: bool,
    pub moved: bool,
    pub store: String,
    pub out: Option<String>,
    pub image: Option<String>,
}

impl Room {
    pub fn needs(&self) -> Vec<(String, Json, String)> {
        needs(&self.titles, self.disc, self.linked, self.moved, (&self.store, self.out.as_deref(), self.image.as_deref()))
    }
}

/// The room a disc needs, as (folder, bytes, what): `disc` its whole size; `linked`: a file of the media cache can be
/// in the disc's folder too without taking room twice; `moved`: the encoded titles become the disc's own files (a
/// Blu-ray), else they are written into others (a DVD) (DECISIONS §499)
pub fn needs(
    titles: &[TitleRoom],
    disc: i64,
    linked: bool,
    moved: bool,
    (store, out, image): (&str, Option<&str>, Option<&str>),
) -> Vec<(String, Json, String)> {
    let sum = |f: &dyn Fn(&TitleRoom) -> i64| titles.iter().map(f).fold(0i64, i64::saturating_add);
    // (a title that is in the cache may still lack its angles: they are counted)
    let encoded = sum(&|t| if t.done { 0 } else { t.bytes * (t.angles + !t.cached as i64) });
    let all = sum(&|t| if t.done { 0 } else { t.bytes * (1 + t.angles) });
    let others = (disc - sum(&|t| t.bytes)).max(0);
    let mut out_bytes = if moved { others } else { disc + sum(&|t| if t.done { 0 } else { t.bytes * t.copies * (1 + t.angles) }) };
    if !linked {
        out_bytes += all;
    }
    let mut v = vec![(store.to_string(), Json::Int(encoded), "the encoded titles".to_string())];
    // (the menus are kept in the cache too; what a Blu-ray's folder has of them is the same files)
    if others > 0 && !(moved && linked) {
        v.push((store.to_string(), Json::Int(others), "the menus".into()));
    }
    if let Some(o) = out.filter(|o| !o.is_empty()) {
        v.push((o.to_string(), Json::Int(out_bytes), "the disc folder".into()));
    }
    if let Some(o) = image.filter(|o| !o.is_empty()) {
        v.push((o.to_string(), Json::Int(disc), "the disc image".into()));
    }
    v
}

/// Whether a file of `from` can be linked into `to` (the same disk, and one that has hard links): tried with an empty one
pub fn links(from: &str, to: &str) -> bool {
    let name = format!(".oncemore-link-{}", crate::pyos::pid_tid());
    let (a, b) = (crate::pypath::join(from, &name), crate::pypath::join(to, &format!("{name}-2")));
    let ok = std::fs::write(&a, b"").and_then(|_| std::fs::hard_link(&a, &b)).is_ok();
    let _ = std::fs::remove_file(&a);
    let _ = std::fs::remove_file(&b);
    ok
}

/// gb(n)
pub fn gb(n: f64) -> String {
    format!("{:.1} GB", n / 1e9)
}

fn existing(folder: &str, host: &dyn Host) -> String {
    let mut folder = crate::pypath::abspath(folder);
    while !host.is_dir(&folder) {
        let up = dirname(&folder);
        if up == folder {
            break;
        }
        folder = up;
    }
    folder
}

/// _known(place): the folder to name for it, the one a hidden folder of oncemore's own is in (§514)
fn known(place: &str, host: &dyn Host) -> String {
    match place.split_once("/.") {
        Some((up, _)) if !up.is_empty() && host.device(up).is_some() && host.device(up) == host.device(place) => up.into(),
        _ => place.into(),
    }
}

/// check(needs, reporter): [{folder, needed, free}]; the reporter's
/// warnings go to `warnings` (also those given before it refuses).
pub fn check(needs: &[(String, Json, String)], host: &dyn Host, warnings: &mut Vec<String>) -> Result<Json> {
    struct Disk {
        dev: u64,
        folder: String,
        needed: i64,
        what: Vec<String>,
    }
    let mut disks: Vec<Disk> = vec![];
    for (folder, n, what) in needs {
        let amount = match n {
            Json::Null | Json::Bool(false) => continue,
            Json::Bool(true) => 1,
            Json::Int(i) => *i,
            Json::Float(x) if x.is_finite() && x.abs() < 9e18 => {
                if *x == 0.0 {
                    continue;
                }
                x.trunc() as i64
            }
            _ => return raise("NotPorted", "an amount that is not a number of bytes"),
        };
        if matches!(n, Json::Int(_) | Json::Float(_)) && n.f() <= 0.0 {
            continue;
        }
        let place = existing(folder, host);
        let Some(dev) = host.device(&place) else {
            continue;
        };
        let d = match disks.iter_mut().position(|d| d.dev == dev) {
            Some(k) => &mut disks[k],
            None => {
                disks.push(Disk {
                    dev,
                    folder: place,
                    needed: 0,
                    what: vec![],
                });
                disks.last_mut().unwrap()
            }
        };
        d.needed += amount;
        if !d.what.contains(what) {
            d.what.push(what.clone());
        }
    }
    let mut out = vec![];
    for d in &disks {
        let Some(free) = host.free_space(&d.folder) else {
            continue;
        };
        let (what, known) = (d.what.join(" and "), known(&d.folder, host));
        let one = d.what.len() == 1 && !what.ends_with("titles") && !crate::contract::as_1_6();
        let need = if one { "needs" } else { "need" };
        if free < d.needed {
            return crate::errors::oncemore(
                "OncemoreError",
                format!(
                    "not enough free space: {what} {need} about {} on the disk of {}, and {} is free",
                    gb(d.needed as f64),
                    known,
                    gb(free as f64)
                ),
                vec![
                    (
                        "hint",
                        Json::str(
                            "Make room on that disk (empty the Trash, remove old builds in output/), \
                             or choose a media cache folder on another disk (Preferences).",
                        ),
                    ),
                    (
                        "details",
                        Json::Obj(vec![
                            ("problem".into(), Json::str("no_space")),
                            ("needed".into(), Json::Int(d.needed)),
                            ("free".into(), Json::Int(free)),
                            ("folder".into(), Json::str(&known)),
                        ]),
                    ),
                ],
            );
        }
        if (free as f64) < d.needed as f64 * (1.0 + MARGIN) {
            warnings.push(format!(
                "little free space: {what} {need} about {} on the disk of {}, and {} is free",
                gb(d.needed as f64),
                known,
                gb(free as f64)
            ));
        }
        out.push(Json::Obj(vec![
            ("folder".into(), Json::str(&d.folder)),
            ("needed".into(), Json::Int(d.needed)),
            ("free".into(), Json::Int(free)),
        ]));
    }
    Ok(Json::Arr(out))
}

#[cfg(test)]
mod tests {
    use super::{needs, TitleRoom};

    /// what each folder needs, all that is in it together
    fn sum(v: Vec<(String, crate::json::Json, String)>) -> Vec<(String, i64)> {
        let mut out: Vec<(String, i64)> = vec![];
        for (f, n, _) in v {
            match out.iter_mut().find(|(k, _)| *k == f) {
                Some((_, m)) => *m += n.f() as i64,
                None => out.push((f, n.f() as i64)),
            }
        }
        out
    }

    #[test]
    fn a_title_is_counted_once() {
        let t = |bytes, cached, angles, copies| TitleRoom { bytes, cached, angles, copies, done: false };
        let at = |s: &str, o: &str, i: &str, v: [i64; 3]| vec![(s.to_string(), v[0]), (o.to_string(), v[1]), (i.to_string(), v[2])];
        let titles = [t(100, false, 0, 0), t(40, true, 0, 0)];
        let to = ("cache", Some("out"), Some("image"));
        // a Blu-ray: the title to encode, the menus, the image; a cached title nothing
        assert_eq!(sum(needs(&titles, 150, true, true, to)), at("cache", "out", "image", [100, 10, 150]));
        // no links: every title and the menus in the disc's folder too
        assert_eq!(sum(needs(&titles, 150, false, true, to)), at("cache", "out", "image", [110, 150, 150]));
        // a DVD's files are written from the titles
        assert_eq!(sum(needs(&titles, 150, true, false, to)), at("cache", "out", "image", [110, 150, 150]));
        assert_eq!(sum(needs(&titles, 150, false, false, to)), at("cache", "out", "image", [110, 290, 150]));
        // after a title: what is left (and the menus, in the cache too when it cannot be linked)
        let after = [TitleRoom { done: true, ..t(100, false, 0, 1) }, t(40, false, 0, 0)];
        assert_eq!(sum(needs(&after, 150, false, true, to)), at("cache", "out", "image", [50, 50, 150]));
        // subtitles are put in a copy; angles are files of their own
        assert_eq!(sum(needs(&[t(100, true, 1, 1)], 110, true, false, ("cache", Some("out"), None)))[..], [
            ("cache".to_string(), 110),
            ("out".to_string(), 310)
        ]);
    }

    /// The sizes the C headers give the structs
    #[test]
    #[cfg(any(all(target_os = "linux", target_pointer_width = "64"), target_os = "macos"))]
    fn the_struct_is_the_systems() {
        let size = std::mem::size_of::<super::FsStat>();
        assert_eq!(size, if cfg!(target_os = "macos") { 2168 } else { 112 });
        let (total, used, free) = super::disk_usage("/").unwrap();
        assert!(total > 0 && (0..=total).contains(&used) && (0..=total).contains(&free));
        assert_eq!(super::disk_usage("/nothing/here"), None);
    }
}
