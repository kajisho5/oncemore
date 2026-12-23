//! The kinds of picture a Blu-ray's folders carry, in one table (2.0):
//! "1080" and "720" are a Blu-ray's own; "1080p" is a title of 50 or 59.94
//! full pictures a second on AVCHD (AVCHD 2.0, level 4.2, 28 Mbit/s in
//! all); "2160" is the 4K Blu-ray (HEVC Main 10). What a stream is written
//! at, checked against and planned with is asked for here.

use crate::errors::{raise, Result};
use crate::py;

/// A rate and its (video_format, frame_rate) codes
pub type Rate = ((i64, i64), (i64, i64));

pub struct Kind {
    pub video: &'static str,
    pub width: i64,
    pub height: i64,
    /// the encoder's level, times ten (H.264) or as ffprobe gives it (HEVC: times thirty)
    pub level: i64,
    /// the transport stream, in bits a second
    pub mux_bps: i64,
    /// the most and the least the picture may take
    pub max_bps: i64,
    pub min_bps: i64,
    /// the coded picture buffer: no more than the stream brings in time
    pub buffer: i64,
    pub hevc: bool,
    pub rates: &'static [Rate],
}

const FILM: (i64, i64) = (24000, 1001);
const NTSC2: (i64, i64) = (60000, 1001);

pub const KINDS: [Kind; 4] = [
    Kind {
        video: "1080", width: 1920, height: 1080, level: 41, mux_bps: 48_000_000, max_bps: 40_000_000, min_bps: 4_000_000,
        buffer: 30_000_000, hevc: false, rates: &[(FILM, (6, 1)), ((25, 1), (4, 3)), ((30000, 1001), (4, 4))],
    },
    Kind {
        video: "720", width: 1280, height: 720, level: 41, mux_bps: 48_000_000, max_bps: 40_000_000, min_bps: 4_000_000,
        buffer: 30_000_000, hevc: false, rates: &[(FILM, (5, 1)), ((50, 1), (5, 6)), (NTSC2, (5, 7))],
    },
    Kind {
        video: "1080p", width: 1920, height: 1080, level: 42, mux_bps: 28_000_000, max_bps: 25_200_000, min_bps: 4_000_000,
        // (with 25 Mbit the pictures of a busy first second came up to 59 ms after they were due: 28 Mbit/s bring less
        // than that in the 0.7 s ffmpeg sends a picture ahead)
        buffer: 18_000_000, hevc: false, rates: &[(FILM, (6, 1)), ((50, 1), (6, 6)), (NTSC2, (6, 7))],
    },
    Kind {
        video: "2160", width: 3840, height: 2160, level: 153, mux_bps: 63_450_000, max_bps: 50_000_000, min_bps: 4_000_000,
        buffer: 50_000_000, hevc: true,
        rates: &[(FILM, (8, 1)), ((24, 1), (8, 2)), ((25, 1), (8, 3)), ((50, 1), (8, 6)), (NTSC2, (8, 7))],
    },
];

/// KINDS[video]
pub fn kind(video: &str) -> Result<&'static Kind> {
    match KINDS.iter().find(|k| k.video == video) {
        Some(k) => Ok(k),
        None => raise("KeyError", py::repr_str(video)),
    }
}

/// ... for what is asked when no answer can be refused: a Blu-ray's 1080
pub fn known(video: &str) -> &'static Kind {
    KINDS.iter().find(|k| k.video == video).unwrap_or(&KINDS[0])
}

impl Kind {
    /// The rate a source of `fps` is shown at: a picture for each field where
    /// the format has no interlaced one
    pub fn fps(&self, fps: (i64, i64)) -> (i64, i64) {
        let twice = match self.video {
            "720" | "1080p" => fps == (25, 1) || fps == (30000, 1001),
            "2160" => fps == (30000, 1001),
            _ => false,
        };
        if twice { (2 * fps.0, fps.1) } else { fps }
    }

    pub fn codes(&self, rate: (i64, i64)) -> Option<(i64, i64)> {
        self.rates.iter().find(|(r, _)| *r == rate).map(|(_, c)| *c)
    }

    /// what the streams themselves may take of the transport stream
    pub fn streams_bps(&self) -> i64 {
        self.mux_bps * 184 / 192 * 99 / 100
    }

    /// The level as a command line has it ("4.1")
    pub fn level_name(&self) -> String {
        py::fixed(self.level as f64 / if self.hevc { 30.0 } else { 10.0 }, 1)
    }
}
