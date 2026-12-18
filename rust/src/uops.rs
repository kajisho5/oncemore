//! oncemore.uops: the remote keys a title or a menu does not allow, as a
//! DVD's prohibited user operations and a Blu-ray's UO mask.

use crate::errors::{key_error, Result};
use crate::json::Json;

/// The names the project uses, in the order the app shows them.
pub const NAMES: [&str; 11] = [
    "next",
    "prev",
    "fast_forward",
    "rewind",
    "pause",
    "stop",
    "search",
    "menu",
    "title",
    "audio",
    "subtitle",
];

/// DVD: UOP numbers (bit n of the big-endian 32-bit field).
fn dvd_uops(name: &str) -> Option<&'static [u32]> {
    Some(match name {
        "search" => &[0, 1, 2, 5],
        "stop" => &[3],
        "prev" => &[6],
        "next" => &[7],
        "fast_forward" => &[8],
        "rewind" => &[9],
        "title" => &[10],
        "menu" => &[11, 12, 13, 14, 15],
        "pause" => &[19],
        "audio" => &[20],
        "subtitle" => &[21],
        _ => return None,
    })
}

/// Blu-ray: UO_mask_table bits, counted from the most significant.
fn bd_uos(name: &str) -> Option<&'static [u32]> {
    Some(match name {
        "menu" => &[0, 24],
        "title" => &[0],
        "search" => &[1, 2, 3],
        "next" => &[4],
        "prev" => &[5],
        "stop" => &[7],
        "pause" => &[8],
        "fast_forward" => &[11],
        "rewind" => &[12],
        "audio" => &[21],
        "subtitle" => &[26, 27],
        _ => return None,
    })
}

fn bits(names: &[Json], table: fn(&str) -> Option<&'static [u32]>, top: bool) -> Result<u64> {
    let mut mask = 0u64;
    for n in names {
        let found = n.as_str().and_then(table);
        let Some(found) = found else { return key_error(n) };
        for &b in found {
            mask |= 1u64 << if top { 63 - b } else { b };
        }
    }
    Ok(mask)
}

pub fn dvd_mask(names: &[Json]) -> Result<u64> {
    bits(names, dvd_uops, false)
}

pub fn bd_mask(names: &[Json]) -> Result<u64> {
    bits(names, bd_uos, true)
}
