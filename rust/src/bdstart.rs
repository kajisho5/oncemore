//! A player's playlist can discard a whole AC-3 PES when only the encoder's
//! 256 samples of priming precede the first picture (§597).
use crate::lpcmfix::{read_pts, write_pts};
use bdmvkit::formats::{AUDIO_PID, VIDEO_PID};
use std::io::{Read, Seek, SeekFrom, Write};

const PACKET: usize = 192;
const PRIMING: u64 = 256 * 90_000 / 48_000;

/// The timestamp on a PES beginning here, relative to the M2TS packet.
fn first_pts(packet: &[u8]) -> Option<(i64, usize, u64)> {
    let ts = &packet[4..];
    if ts[0] != 0x47 || ts[1] & 0xc0 != 0x40 || ts[3] & 0xd0 != 0x10 {
        return None;
    }
    let pid = i64::from(u16::from_be_bytes([ts[1], ts[2]]) & 0x1fff);
    let start = 8 + if ts[3] & 0x20 == 0 { 0 } else { 1 + usize::from(ts[4]) };
    let pes = packet.get(start..start + 14)?;
    if pes[..3] != [0, 0, 1] || pes[7] & 0x80 == 0 || pes[8] < 5 {
        return None;
    }
    Some((pid, start + 9, read_pts(&pes[9..])))
}

/// A fresh encode is still private. For an older cached title detach the
/// work file first, since it can share an inode with an earlier disc.
pub(crate) fn align(path: &str, tracks: usize, cached: bool) -> std::io::Result<()> {
    let file = std::fs::File::open(path)?;
    let mut picture = None;
    let mut audio = vec![None; tracks];
    let mut reader = std::io::BufReader::with_capacity(32 * PACKET, file);
    let mut packet = [0; PACKET];
    // Only inspect the beginning, even on an incomplete stream.
    for i in 0..32768 {
        match reader.read_exact(&mut packet) {
            Err(e) if e.kind() == std::io::ErrorKind::UnexpectedEof => break,
            result => result?,
        }
        let Some((pid, at, pts)) = first_pts(&packet) else { continue };
        if pid == VIDEO_PID && picture.is_none() {
            picture = Some(pts);
        } else if (AUDIO_PID..AUDIO_PID + tracks as i64).contains(&pid) {
            audio[(pid - AUDIO_PID) as usize].get_or_insert((pts, i * PACKET + at, packet[at] & 0xf0));
        }
        if picture.is_some() && audio.iter().all(Option::is_some) { break; }
    }
    let Some(start) = picture else { return Ok(()) };
    let offsets: Vec<usize> = audio.into_iter().flatten()
        .filter_map(|(pts, at, prefix)| (prefix == 0x20 && pts + PRIMING == start).then_some(at)).collect();
    if offsets.is_empty() { return Ok(()); }
    drop(reader);
    let update = |target: &str| -> std::io::Result<()> {
        let mut out = std::fs::OpenOptions::new().write(true).open(target)?;
        let mut stamp = [0x20; 5];
        write_pts(&mut stamp, start);
        for at in offsets {
            out.seek(SeekFrom::Start(at as u64))?;
            out.write_all(&stamp)?;
        }
        Ok(())
    };
    if !cached { return update(path); }
    let tmp = format!("{path}.start");
    let result = (|| {
        std::fs::copy(path, &tmp)?;
        update(&tmp)?;
        std::fs::rename(&tmp, path)
    })();
    if result.is_err() { let _ = std::fs::remove_file(&tmp); }
    result
}
