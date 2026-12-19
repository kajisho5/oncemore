//! oncemore.space: free disk space checked before a job writes much
//! (DECISIONS §188). The disks are asked through `build::Host`.

use crate::build::{dirname, normpath, Host};
use crate::errors::{raise, Result};
use crate::json::Json;

pub const MARGIN: f64 = 0.10;

/// gb(n)
pub fn gb(n: f64) -> String {
    format!("{:.1} GB", n / 1e9)
}

fn existing(folder: &str, host: &dyn Host) -> String {
    let mut folder = normpath(folder);
    while !host.is_dir(&folder) {
        let up = dirname(&folder);
        if up == folder {
            break;
        }
        folder = up;
    }
    folder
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
        if !folder.starts_with('/') {
            return raise("NotPorted", "a relative folder");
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
        let what = d.what.join(" and ");
        if free < d.needed {
            return crate::errors::oncemore(
                "OncemoreError",
                format!(
                    "not enough free space: {what} need about {} on the disk of {}, and {} is free",
                    gb(d.needed as f64),
                    d.folder,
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
                            ("folder".into(), Json::str(&d.folder)),
                        ]),
                    ),
                ],
            );
        }
        if (free as f64) < d.needed as f64 * (1.0 + MARGIN) {
            warnings.push(format!(
                "little free space: {what} need about {} on the disk of {}, and {} is free",
                gb(d.needed as f64),
                d.folder,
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
