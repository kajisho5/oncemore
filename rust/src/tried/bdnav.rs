//! A Blu-ray's navigation: index.bdmv, MovieObject.bdmv, the playlists with their stream tables and marks, the clip
//! information with its entry points, and the button pages of a menu clip.
//!
//! Written from the published patents (US 7,865,062 and its family for the clip information and playlists, US
//! 7,720,355 for the navigation commands, US 8,849,094 for the button streams) and the names in libbluray's public
//! headers. Times are 45 kHz as in these files, unless a field says otherwise. A camera's short names (INDEX.BDM,
//! 00000.MPL, 00000.CPI, 00000.MTS) are read as well.

use super::files::Files;
use super::{damaged, no_file, not_known, words_of, Part};
use crate::errors::Result;

const MAX_FILE: u64 = 64 << 20;
const PACKET: usize = 192;

/// What a title or key of the index starts.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Start {
    /// nothing is set
    Nothing,
    /// a movie object; `menu`: it is one of menus (interactive), not of a film
    Object { number: u16, menu: bool },
    /// a program in Java, by the name of its object
    Java { name: String, menu: bool },
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct IndexTitle {
    pub start: Start,
    /// 0 free, 1 not by the title search, 3 hidden as well
    pub access: u8,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Index {
    /// "0100" a camera, "0200" a Blu-ray, "0300" one in 4K
    pub version: String,
    /// as the disc says: 4 1080i, 5 720p, 6 1080p, 8 2160p ...; 0 when not said
    pub video_format: u8,
    pub frame_rate: u8,
    pub first_play: Start,
    pub top_menu: Start,
    pub titles: Vec<IndexTitle>,
}

/// A movie object.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Object {
    /// a menu called from it can come back
    pub resume: bool,
    /// the menu key, the title search do nothing
    pub no_menu_call: bool,
    pub no_title_search: bool,
    pub commands: Vec<[u8; 12]>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum StreamKind {
    Video,
    Audio,
    Subtitle,
    Buttons,
    SecondAudio,
    SecondVideo,
    /// a picture-in-picture's subtitles
    SecondSubtitle,
    /// the second layer of a 4K picture
    VideoLayer,
}

/// A stream and what is said of it. Codes are the disc's own; what a coding does not have is 0 or "".
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Stream {
    pub kind: StreamKind,
    pub pid: u16,
    /// the sub path it comes from; None: in the clip of the play item itself
    pub sub_path: Option<u8>,
    /// 0x02 MPEG-2, 0x1B H.264, 0xEA VC-1, 0x24 HEVC; 0x80 LPCM, 0x81 AC-3, 0x82 DTS, 0x83 TrueHD, 0x84 E-AC-3, 0x85 and
    /// 0x86 DTS-HD, 0xA1 and 0xA2 second sound; 0x90 pictures, 0x91 buttons, 0x92 text
    pub coding: u8,
    /// a picture's format and rate; a sound's layout (1 one channel, 3 two, 6 more, 12 two and more) and rate
    pub format: u8,
    pub rate: u8,
    /// the clip information only: 2 4:3, 3 16:9
    pub aspect: u8,
    /// HEVC: 0 SDR, 1 HDR10, 2 Dolby Vision; and 1 BT.709, 2 BT.2020
    pub dynamic_range: u8,
    pub colour_space: u8,
    pub hdr10_plus: bool,
    /// text subtitles: how their characters are written
    pub characters: u8,
    /// ISO 639-2, "" when not said
    pub lang: String,
    /// the entry (playlist: where it is, empty in a clip information) and the attributes as written, with their lengths
    pub entry: Vec<u8>,
    pub attributes: Vec<u8>,
}

/// One angle's clip.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ClipRef {
    /// "00001"
    pub clip: String,
    /// "M2TS" (or "FMTS")
    pub codec: String,
    pub clock: u8,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Still {
    None,
    Seconds(u16),
    /// until a key
    Held,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PlayItem {
    /// the clip, and that of each further angle
    pub angles: Vec<ClipRef>,
    pub different_sounds: bool,
    pub seamless_angles: bool,
    /// how it joins the item before: 1 with a break, 5 and 6 without
    pub connection: u8,
    pub start: u32,
    pub end: u32,
    /// the remote keys that do nothing, bit 63 the first of the table
    pub prohibited: u64,
    pub random_access: bool,
    pub still: Still,
    /// in the order the numbers of the tracks follow
    pub streams: Vec<Stream>,
}

impl PlayItem {
    pub fn clip(&self) -> &str {
        self.angles.first().map_or("", |a| a.clip.as_str())
    }

    pub fn of(&self, kind: StreamKind) -> impl Iterator<Item = &Stream> {
        self.streams.iter().filter(move |s| s.kind == kind)
    }
}

/// A piece of a sub path: sound, subtitles or buttons from another clip.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SubItem {
    pub clips: Vec<ClipRef>,
    pub connection: u8,
    pub start: u32,
    pub end: u32,
    /// the play item it goes with and the time there
    pub item: u16,
    pub at: u32,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SubPath {
    /// 2 sound of a slide show, 3 a pop-up menu's buttons, 4 text subtitles, 5 to 7 second picture or sound, 8 to 10 3D
    pub kind: u8,
    pub repeat: bool,
    pub items: Vec<SubItem>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Mark {
    /// 1 a chapter, 2 a link point
    pub kind: u8,
    /// the play item, from 0
    pub item: u16,
    /// on that item's clock
    pub time: u32,
    pub pid: u16,
    pub duration: u32,
}

/// Data beside the tables (3D, 4K colours), named by two numbers.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Extension {
    pub kind: u16,
    pub version: u16,
    pub data: Vec<u8>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Playlist {
    pub version: String,
    /// 1 in order, 2 at random, 3 shuffled
    pub playback: u8,
    pub count: u16,
    pub prohibited: u64,
    /// random access, sound mix, lossless bypass, 3D, 4K conversion: the word as written
    pub flags: u16,
    pub items: Vec<PlayItem>,
    pub sub_paths: Vec<SubPath>,
    pub marks: Vec<Mark>,
    pub extensions: Vec<Extension>,
    /// the file
    pub raw: Vec<u8>,
}

impl Playlist {
    /// Its length in 45 kHz (angle 1).
    pub fn duration(&self) -> u64 {
        self.items.iter().map(|i| (i.end - i.start) as u64).sum()
    }

    /// The chapters' starts from the playlist's start, 45 kHz.
    pub fn chapters(&self) -> Vec<u64> {
        let mut before = vec![0u64];
        for i in &self.items {
            before.push(before[before.len() - 1] + (i.end - i.start) as u64);
        }
        self.marks
            .iter()
            .filter(|m| m.kind == 1)
            .map(|m| before[m.item as usize] + m.time.saturating_sub(self.items[m.item as usize].start) as u64)
            .collect()
    }
}

/// A place a player can start from: a key picture's time and source packet.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct EntryPoint {
    /// 90 kHz, its lowest 9 bits not known (0)
    pub pts: u64,
    pub packet: u32,
    pub angle_change: bool,
    /// a step of how long the key picture is, 0 not said
    pub size: u8,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct EntryMap {
    pub pid: u16,
    pub kind: u8,
    pub points: Vec<EntryPoint>,
}

/// A stretch of a clip on one clock.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Clock {
    pub id: u8,
    pub pcr_pid: u16,
    /// the source packet it begins with
    pub packet: u32,
    pub start: u32,
    pub end: u32,
}

/// A stretch of a clip with the same streams.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Program {
    pub packet: u32,
    pub map_pid: u16,
    pub streams: Vec<Stream>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Clip {
    pub version: String,
    pub stream_type: u8,
    /// 1 a film, 2 a slide show with its own time, 3 one to be looked through, 6 text subtitles ...
    pub application: u8,
    /// bytes a second
    pub rate: u32,
    /// of 192 bytes
    pub packets: u32,
    pub clocks: Vec<Clock>,
    pub programs: Vec<Program>,
    pub maps: Vec<EntryMap>,
    pub extensions: Vec<Extension>,
    /// the file: it goes on a new disc as it is
    pub raw: Vec<u8>,
}

impl Clip {
    /// The entry points of the picture (the first map).
    pub fn points(&self) -> &[EntryPoint] {
        self.maps.first().map_or(&[], |m| &m.points)
    }
}

/// The files of a Blu-ray's navigation. A playlist or clip information that cannot be read keeps its error here, so that
/// the others can be used.
#[derive(Clone, Debug)]
pub struct Bluray {
    /// "BDMV", or a camera's "PRIVATE/AVCHD/BDMV"
    pub folder: String,
    pub index: Index,
    pub objects: Vec<Object>,
    /// by their numbers, in order
    pub playlists: Vec<(u32, Result<Playlist>)>,
    /// by their names ("00001"), in order
    pub clips: Vec<(String, Result<Clip>)>,
    pub notes: Vec<String>,
}

/// The whole navigation. `folder` is where index.bdmv is, as `Files::discs` gives it.
pub fn read(files: &Files, folder: &str) -> Result<Bluray> {
    let mut notes = vec![];
    let index = with_spare(files, folder, &["index.bdmv", "INDEX.BDM"], &mut notes, parse_index)?;
    let objects = with_spare(files, folder, &["MovieObject.bdmv", "MOVIEOBJ.BDM"], &mut notes, parse_objects)?;
    let mut playlists = vec![];
    for (name, _) in numbered(files, &format!("{folder}/PLAYLIST"), &["MPLS", "MPL"])? {
        let number = name.parse::<u32>().unwrap_or(0);
        playlists.push((number, playlist(files, folder, number, &mut notes)));
    }
    let mut clips = vec![];
    for (name, _) in numbered(files, &format!("{folder}/CLIPINF"), &["CLPI", "CPI"])? {
        let c = clip(files, folder, &name, &mut notes);
        clips.push((name, c));
    }
    Ok(Bluray { folder: folder.to_string(), index, objects, playlists, clips, notes })
}

/// the files of five digits with one of these endings in a folder: (digits, path), in order
fn numbered(files: &Files, folder: &str, endings: &[&str]) -> Result<Vec<(String, String)>> {
    if files.entry(folder)?.is_none() {
        return Ok(vec![]);
    }
    let mut out: Vec<(String, String)> = vec![];
    for e in files.list(folder)? {
        let Some((stem, end)) = e.name.split_once('.') else { continue };
        if !e.folder && stem.len() == 5 && stem.bytes().all(|c| c.is_ascii_digit()) && endings.contains(&end.to_ascii_uppercase().as_str())
            && !out.iter().any(|(s, _)| s == stem)
        {
            out.push((stem.to_string(), format!("{folder}/{}", e.name)));
        }
    }
    Ok(out)
}

/// a file read by the first of its names that is there, and its copy in BACKUP when it cannot be
fn with_spare<T>(files: &Files, folder: &str, names: &[&str], notes: &mut Vec<String>, get: impl Fn(&str, &[u8]) -> Result<T>) -> Result<T> {
    let one = |folder: &str| -> Result<T> {
        for n in names {
            let path = format!("{folder}/{n}");
            if files.has(&path) {
                return get(&path, &files.whole(&path, MAX_FILE)?);
            }
        }
        no_file(&format!("{folder}/{}", names[0]))
    };
    let first = match one(folder) {
        Ok(v) => return Ok(v),
        Err(e) => e,
    };
    match one(&format!("{folder}/BACKUP")) {
        Ok(v) => {
            notes.push(format!("{}; its copy in BACKUP was used", words_of(&first)));
            Ok(v)
        }
        Err(_) => Err(first),
    }
}

/// Playlist `number`, from its file or its copy.
pub fn playlist(files: &Files, folder: &str, number: u32, notes: &mut Vec<String>) -> Result<Playlist> {
    let names = [format!("PLAYLIST/{number:05}.mpls"), format!("PLAYLIST/{number:05}.MPL")];
    with_spare(files, folder, &[&names[0], &names[1]], notes, parse_playlist)
}

/// The clip information of clip `name` ("00001"), from its file or its copy.
pub fn clip(files: &Files, folder: &str, name: &str, notes: &mut Vec<String>) -> Result<Clip> {
    let names = [format!("CLIPINF/{name}.clpi"), format!("CLIPINF/{name}.CPI")];
    with_spare(files, folder, &[&names[0], &names[1]], notes, parse_clip)
}

/// The path of a clip's stream, None when it is not there.
pub fn stream_file(files: &Files, folder: &str, name: &str) -> Result<Option<String>> {
    for n in [format!("{folder}/STREAM/{name}.m2ts"), format!("{folder}/STREAM/{name}.MTS")] {
        if let Some(p) = files.real(&n)? {
            return Ok(Some(p));
        }
    }
    Ok(None)
}

impl Bluray {
    pub fn playlist(&self, number: u32) -> Option<&Playlist> {
        self.playlists.iter().find(|(n, _)| *n == number).and_then(|(_, p)| p.as_ref().ok())
    }

    pub fn clip(&self, name: &str) -> Option<&Clip> {
        self.clips.iter().find(|(n, _)| n == name).and_then(|(_, c)| c.as_ref().ok())
    }
}

// -- the files' tables --------------------------------------------------------------------------------------------------

/// the file's mark and version
fn head<'a>(file: &'a str, d: &'a [u8], mark: &[u8; 4]) -> Result<(Part<'a>, String)> {
    let p = Part::new(file, "the file", d);
    if p.bytes(0, 4)? != mark {
        return damaged(file, format!("it does not begin with {}", String::from_utf8_lossy(mark)));
    }
    let version = p.code(4, 4)?;
    if !matches!(version.as_str(), "0100" | "0200" | "0240" | "0300") {
        return not_known(file, format!("version \"{version}\""));
    }
    Ok((p, version))
}

/// a table that begins with its length in four bytes, without them
fn block<'a>(p: &Part<'a>, at: usize, what: &'a str) -> Result<Part<'a>> {
    let n = p.from(at, what)?.u32(0)? as usize;
    p.part(at + 4, n, what)
}

fn extensions(p: &Part, at: usize) -> Result<Vec<Extension>> {
    if at == 0 {
        return Ok(vec![]);
    }
    let n = p.from(at, "the extension data")?.u32(0)? as usize;
    if n == 0 {
        return Ok(vec![]);
    }
    // (addresses count from the length word)
    let t = p.part(at, n + 4, "the extension data")?;
    let mut out = vec![];
    for k in 0..t.u8(11)? as usize {
        let e = t.part(12 + 12 * k, 12, "the extension data")?;
        out.push(Extension {
            kind: e.u16(0)?,
            version: e.u16(2)?,
            data: t.bytes(e.u32(4)? as usize, e.u32(8)? as usize)?.to_vec(),
        });
    }
    Ok(out)
}

/// index.bdmv from its bytes; `file` is for the errors.
pub fn parse_index(file: &str, d: &[u8]) -> Result<Index> {
    let (p, version) = head(file, d, b"INDX")?;
    let app = block(&p, 40, "the disc's settings")?;
    let format = app.u8(1)?;
    let t = block(&p, p.u32(8)? as usize, "the index")?;
    let start = |at: usize| -> Result<(Start, u8)> {
        let e = t.part(at, 12, "the index")?;
        let (kind, access, menu) = (e.u8(0)? >> 6, e.u8(0)? >> 4 & 3, e.u8(4)? >> 6 & 1 == 1);
        let s = match kind {
            1 => match e.u16(6)? {
                0xFFFF => Start::Nothing,
                number => Start::Object { number, menu },
            },
            2 => Start::Java { name: e.code(6, 5)?, menu },
            0 => Start::Nothing,
            k => return not_known(file, format!("a title of kind {k}")),
        };
        Ok((s, access))
    };
    let mut titles = vec![];
    for k in 0..t.u16(24)? as usize {
        let (start, access) = start(26 + 12 * k)?;
        titles.push(IndexTitle { start, access });
    }
    Ok(Index { version, video_format: format >> 4, frame_rate: format & 15, first_play: start(0)?.0, top_menu: start(12)?.0, titles })
}

/// MovieObject.bdmv from its bytes.
pub fn parse_objects(file: &str, d: &[u8]) -> Result<Vec<Object>> {
    let (p, _) = head(file, d, b"MOBJ")?;
    let t = block(&p, 40, "the list of movie objects")?;
    let (mut out, mut at) = (vec![], 6);
    for _ in 0..t.u16(4)? {
        let (flags, n) = (t.u8(at)?, t.u16(at + 2)? as usize);
        let commands = t.bytes(at + 4, 12 * n)?.chunks_exact(12).map(command).collect();
        out.push(Object { resume: flags & 0x80 != 0, no_menu_call: flags & 0x40 != 0, no_title_search: flags & 0x20 != 0, commands });
        at += 4 + 12 * n;
    }
    Ok(out)
}

fn command(b: &[u8]) -> [u8; 12] {
    let mut c = [0; 12];
    c.copy_from_slice(&b[..12]);
    c
}

/// a clip's name, coding and (after `skip` bytes) clock
fn clip_ref(p: &Part, at: usize, clock: usize) -> Result<ClipRef> {
    let clip = p.code(at, 5)?;
    if clip.len() != 5 || !clip.bytes().all(|c| c.is_ascii_digit()) {
        return damaged(p.file, "a clip's name is not five digits");
    }
    Ok(ClipRef { clip, codec: p.code(at + 5, 4)?, clock: p.u8(clock)? })
}

/// xxxxx.mpls from its bytes.
pub fn parse_playlist(file: &str, d: &[u8]) -> Result<Playlist> {
    let (p, version) = head(file, d, b"MPLS")?;
    let app = block(&p, 40, "the playlist's settings")?;
    let t = block(&p, p.u32(8)? as usize, "the list of play items")?;
    let (items, paths) = (t.u16(2)? as usize, t.u16(4)? as usize);
    let mut at = 6;
    let (mut list, mut subs, mut marks) = (vec![], vec![], vec![]);
    for _ in 0..items {
        let i = t.part(at + 2, t.u16(at)? as usize, "a play item")?;
        at += 2 + i.len();
        list.push(play_item(&i)?);
    }
    for _ in 0..paths {
        let s = block(&t, at, "a sub path")?;
        at += 4 + s.len();
        subs.push(sub_path(&s)?);
    }
    match p.u32(12)? as usize {
        0 => {}
        m => {
            let t = block(&p, m, "the list of marks")?;
            for k in 0..t.u16(0)? as usize {
                let m = t.part(2 + 14 * k, 14, "the list of marks")?;
                let mark = Mark { kind: m.u8(1)?, item: m.u16(2)?, time: m.u32(4)?, pid: m.u16(8)?, duration: m.u32(10)? };
                if mark.item as usize >= list.len() {
                    return damaged(file, format!("mark {} is on play item {}, which is not there", k + 1, mark.item));
                }
                marks.push(mark);
            }
        }
    }
    Ok(Playlist {
        version,
        playback: app.u8(1)?,
        count: app.u16(2)?,
        prohibited: app.u64(4)?,
        flags: app.u16(12)?,
        items: list,
        sub_paths: subs,
        marks,
        extensions: extensions(&p, p.u32(16)? as usize)?,
        raw: d.to_vec(),
    })
}

fn play_item(i: &Part) -> Result<PlayItem> {
    let mut angles = vec![clip_ref(i, 0, 11)?];
    let word = i.u16(9)?;
    let (start, end) = (i.u32(12)?, i.u32(16)?);
    if end < start {
        return damaged(i.file, "a play item ends before it starts");
    }
    let still = match (i.u8(29)?, i.u16(30)?) {
        (0, _) => Still::None,
        (1, n) => Still::Seconds(n),
        (2, _) => Still::Held,
        (k, _) => return not_known(i.file, format!("a still of kind {k}")),
    };
    let (mut at, mut flags) = (32, 0);
    if word & 0x10 != 0 {
        let n = i.u8(at)? as usize;
        flags = i.u8(at + 1)?;
        at += 2;
        for _ in 1..n {
            angles.push(clip_ref(i, at, at + 9)?);
            at += 10;
        }
    }
    let t = i.part(at + 2, i.u16(at)? as usize, "a play item's streams")?;
    Ok(PlayItem {
        angles,
        different_sounds: flags & 2 != 0,
        seamless_angles: flags & 1 != 0,
        connection: (word & 15) as u8,
        start,
        end,
        prohibited: i.u64(20)?,
        random_access: i.u8(28)? & 0x80 == 0,
        still,
        streams: stream_table(&t)?,
    })
}

fn sub_path(s: &Part) -> Result<SubPath> {
    let (kind, repeat, n) = (s.u8(1)?, s.u8(3)? & 1 != 0, s.u8(5)?);
    let (mut at, mut items) = (6, vec![]);
    for _ in 0..n {
        let i = s.part(at + 2, s.u16(at)? as usize, "a sub path's item")?;
        at += 2 + i.len();
        let mut clips = vec![clip_ref(&i, 0, 13)?];
        let flags = i.u8(12)?;
        if flags & 1 != 0 {
            for k in 1..i.u8(28)? as usize {
                let c = 30 + 10 * (k - 1);
                clips.push(clip_ref(&i, c, c + 9)?);
            }
        }
        items.push(SubItem { clips, connection: flags >> 1 & 15, start: i.u32(14)?, end: i.u32(18)?, item: i.u16(22)?, at: i.u32(24)? });
    }
    Ok(SubPath { kind, repeat, items })
}

/// a play item's stream table, without its length
fn stream_table(t: &Part) -> Result<Vec<Stream>> {
    let count = |k: usize| -> Result<usize> { Ok(t.u8(2 + k)? as usize) };
    // the counts: picture, sound, subtitles, buttons, second sound, second picture, its subtitles, picture layer
    use StreamKind::*;
    let order = [(Video, 0), (Audio, 1), (Subtitle, 2), (SecondSubtitle, 6), (Buttons, 3), (SecondAudio, 4), (SecondVideo, 5), (VideoLayer, 7)];
    let (mut at, mut out) = (14, vec![]);
    for (kind, k) in order {
        for _ in 0..count(k)? {
            let (entry, attributes) = (t.part(at, 1 + t.u8(at)? as usize, "a stream's place")?, at + 1 + t.u8(at)? as usize);
            let coded = t.part(attributes, 1 + t.u8(attributes)? as usize, "a stream's attributes")?;
            at = attributes + coded.len();
            let (pid, sub_path) = match entry.u8(1)? {
                1 => (entry.u16(2)?, None),
                2 => (entry.u16(4)?, Some(entry.u8(2)?)),
                3 | 4 => (entry.u16(3)?, Some(entry.u8(2)?)),
                k => return not_known(t.file, format!("a stream that is kept in way {k}")),
            };
            let mut s = attributes_of(&coded, kind, pid, false)?;
            s.sub_path = sub_path;
            s.entry = entry.d.to_vec();
            out.push(s);
            // second streams say with which others they may be played: one or two lists of numbers
            let lists = match kind {
                SecondAudio => 1,
                SecondVideo => 2,
                _ => 0,
            };
            for _ in 0..lists {
                let n = t.u8(at)? as usize;
                t.bytes(at, 2 + n + n % 2)?;
                at += 2 + n + n % 2;
            }
        }
    }
    Ok(out)
}

/// A stream's attributes: their length, the coding, and what that coding says. A clip information says more of a picture.
fn attributes_of(a: &Part, kind: StreamKind, pid: u16, clip: bool) -> Result<Stream> {
    let coding = a.u8(1)?;
    let mut s = Stream {
        kind,
        pid,
        sub_path: None,
        coding,
        format: 0,
        rate: 0,
        aspect: 0,
        dynamic_range: 0,
        colour_space: 0,
        hdr10_plus: false,
        characters: 0,
        lang: String::new(),
        entry: vec![],
        attributes: a.d.to_vec(),
    };
    let halves = |v: u8| (v >> 4, v & 15);
    match coding {
        0x01 | 0x02 | 0x1B | 0x20 | 0x24 | 0xEA => {
            (s.format, s.rate) = halves(a.u8(2)?);
            // in a clip information the shape of the picture stands in between
            let more = if clip {
                s.aspect = a.u8(3)? >> 4;
                4
            } else {
                3
            };
            if coding == 0x24 {
                (s.dynamic_range, s.colour_space) = halves(a.u8(more)?);
                s.hdr10_plus = a.u8(more + 1)? & if clip { 0x80 } else { 0x40 } != 0;
            }
        }
        0x03 | 0x04 | 0x80..=0x86 | 0xA1 | 0xA2 => {
            (s.format, s.rate) = halves(a.u8(2)?);
            s.lang = language(a, 3)?;
        }
        0x90 | 0x91 => s.lang = language(a, 2)?,
        0x92 => {
            s.characters = a.u8(2)?;
            s.lang = language(a, 3)?;
        }
        c => return not_known(a.file, format!("a stream of coding 0x{c:02X}")),
    }
    Ok(s)
}

/// three letters, else ""
fn language(a: &Part, at: usize) -> Result<String> {
    let s = a.code(at, 3)?.to_ascii_lowercase();
    Ok(if s.bytes().all(|c| c.is_ascii_lowercase()) { s } else { String::new() })
}

/// xxxxx.clpi from its bytes.
pub fn parse_clip(file: &str, d: &[u8]) -> Result<Clip> {
    let (p, version) = head(file, d, b"HDMV")?;
    let info = block(&p, 40, "the clip's description")?;
    let t = block(&p, p.u32(8)? as usize, "the list of clocks")?;
    let (mut at, mut clocks) = (2, vec![]);
    for k in 0..t.u8(1)? {
        let (n, first) = (t.u8(at + 4)?, t.u8(at + 5)?);
        if k > 0 {
            return not_known(file, "a clip with more than one arrival clock");
        }
        at += 6;
        for j in 0..n {
            let c = t.part(at, 14, "the list of clocks")?;
            at += 14;
            clocks.push(Clock { id: first.wrapping_add(j), pcr_pid: c.u16(0)?, packet: c.u32(2)?, start: c.u32(6)?, end: c.u32(10)? });
        }
    }
    let t = block(&p, p.u32(12)? as usize, "the list of streams")?;
    let (mut at, mut programs) = (2, vec![]);
    for _ in 0..t.u8(1)? {
        let (packet, map_pid, n) = (t.u32(at)?, t.u16(at + 4)?, t.u8(at + 6)?);
        at += 8;
        let mut streams = vec![];
        for _ in 0..n {
            let pid = t.u16(at)?;
            let a = t.part(at + 2, 1 + t.u8(at + 2)? as usize, "a stream's attributes")?;
            at += 2 + a.len();
            let kind = match a.u8(1)? {
                0x80..=0x86 | 0x03 | 0x04 => StreamKind::Audio,
                0xA1 | 0xA2 => StreamKind::SecondAudio,
                0x90 | 0x92 => StreamKind::Subtitle,
                0x91 => StreamKind::Buttons,
                _ => StreamKind::Video,
            };
            streams.push(attributes_of(&a, kind, pid, true)?);
        }
        programs.push(Program { packet, map_pid, streams });
    }
    let packets = info.u32(12)?;
    Ok(Clip {
        version,
        stream_type: info.u8(2)?,
        application: info.u8(3)?,
        rate: info.u32(8)?,
        packets,
        clocks,
        programs,
        maps: entry_maps(&p, packets)?,
        extensions: extensions(&p, p.u32(24)? as usize)?,
        raw: d.to_vec(),
    })
}

fn entry_maps(p: &Part, packets: u32) -> Result<Vec<EntryMap>> {
    let t = match p.u32(16)? as usize {
        0 => return Ok(vec![]),
        at => block(p, at, "the map of entry points")?,
    };
    if t.len() == 0 {
        return Ok(vec![]);
    }
    if t.u16(0)? & 15 != 1 {
        return not_known(p.file, format!("a map of entry points of kind {}", t.u16(0)? & 15));
    }
    let m = t.from(2, "the map of entry points")?;
    let mut out = vec![];
    for k in 0..m.u8(1)? as usize {
        let e = m.part(2 + 12 * k, 12, "the map of entry points")?;
        // 10 bits not used, 4 kind, 16 coarse entries, 18 fine ones
        let bits = (e.u16(2)? as u64) << 32 | e.u32(4)? as u64;
        let (kind, coarse, fine) = ((bits >> 34 & 15) as u8, (bits >> 18 & 0xFFFF) as usize, (bits & 0x3FFFF) as usize);
        let s = m.from(e.u32(8)? as usize, "a stream's entry points")?;
        let small = s.u32(0)? as usize;
        let small = s.part(small, 4 * fine, "a stream's fine entry points")?;
        let mut points = Vec::with_capacity(fine);
        let mut from = 0;
        for j in 0..coarse {
            let (a, high) = (s.u32(4 + 8 * j)?, s.u32(8 + 8 * j)?);
            let first = (a >> 14) as usize;
            let to = if j + 1 < coarse { (s.u32(12 + 8 * j)? >> 14) as usize } else { fine };
            if first != from || to < first || to > fine {
                return damaged(p.file, "its entry points are not in order");
            }
            from = to;
            for i in first..to {
                let v = small.u32(4 * i)?;
                // the coarse and the fine time have one bit in common, bit 19
                let pts = ((a & 0x3FFF & !1) as u64) << 19 | ((v >> 17 & 0x7FF) as u64) << 9;
                let packet = high & !0x1FFFF | v & 0x1FFFF;
                if packet >= packets {
                    return damaged(p.file, "an entry point lies behind the clip's end");
                }
                points.push(EntryPoint { pts, packet, angle_change: v >> 31 != 0, size: (v >> 28 & 7) as u8 });
            }
        }
        if from != fine || points.windows(2).any(|w| w[0].packet >= w[1].packet) {
            return damaged(p.file, "its entry points are not in order");
        }
        out.push(EntryMap { pid: e.u16(0)?, kind, points });
    }
    Ok(out)
}

// -- a menu's buttons -----------------------------------------------------------------------------------------------------

/// A state of a button: the picture shown, or the pictures from one number to the other in turn.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Look {
    /// None: nothing is shown
    pub pictures: Option<(u16, u16)>,
    pub repeat: bool,
    /// the number of a sound in sound.bdmv, None without
    pub sound: Option<u8>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct MenuButton {
    pub id: u16,
    /// the number keys, 0xFFFF none
    pub number: u16,
    pub auto: bool,
    pub x: u16,
    pub y: u16,
    /// the buttons' ids the arrow keys go to
    pub up: u16,
    pub down: u16,
    pub left: u16,
    pub right: u16,
    pub normal: Look,
    pub chosen: Look,
    pub pressed: Look,
    pub commands: Vec<[u8; 12]>,
}

/// Buttons of which one at a time is there.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Group {
    /// the id of the one there at first, 0xFFFF none
    pub first: u16,
    pub buttons: Vec<MenuButton>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Page {
    pub id: u8,
    pub version: u8,
    pub prohibited: u64,
    /// it comes or goes with an effect
    pub effects: bool,
    /// pictures of a button's animation: one every this many of the film's
    pub animation: u8,
    /// the ids of the button chosen at first and of the one pressed when the time is over, 0xFFFF none
    pub choose: u16,
    pub press: u16,
    pub palette: u8,
    pub groups: Vec<Group>,
}

/// A picture of a button: numbers of colours, row by row.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Picture {
    pub id: u16,
    pub width: u16,
    pub height: u16,
    pub pixels: Vec<u8>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Palette {
    pub id: u8,
    /// Y, Cr, Cb, opacity; what is not set is clear
    pub colours: Vec<[u8; 4]>,
}

/// A button stream's first composition.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Menu {
    pub width: u16,
    pub height: u16,
    pub frame_rate: u8,
    /// it comes with the pop-up key; else it is always there
    pub popup: bool,
    /// 90 kHz, 0 not set: when the page goes away, and when `press` is pressed (only when not in a file of its own)
    pub ends: u64,
    pub choose_until: u64,
    /// 90 kHz without a key until the first page comes back, 0 never
    pub idle: u32,
    pub pages: Vec<Page>,
    pub palettes: Vec<Palette>,
    pub pictures: Vec<Picture>,
}

impl Menu {
    /// A picture in red, green, blue and opacity with a page's palette; None when one of the two is not there.
    pub fn rgba(&self, picture: u16, palette: u8) -> Option<Vec<u8>> {
        let p = self.pictures.iter().find(|p| p.id == picture)?;
        let c = self.palettes.iter().find(|c| c.id == palette)?;
        // (a menu is in the colours of its picture: BT.709 from 720 lines on)
        let hd = self.height >= 720;
        let table: Vec<[u8; 4]> = c.colours.iter().map(|&[y, cr, cb, a]| {
            let (y, cb, cr) = (1.164383 * (y as f64 - 16.0), cb as f64 - 128.0, cr as f64 - 128.0);
            let rgb = if hd {
                [y + 1.792741 * cr, y - 0.213249 * cb - 0.532909 * cr, y + 2.112402 * cb]
            } else {
                [y + 1.596027 * cr, y - 0.391762 * cb - 0.812968 * cr, y + 2.017232 * cb]
            }
            .map(|v| v.round().clamp(0.0, 255.0) as u8);
            [rgb[0], rgb[1], rgb[2], a]
        }).collect();
        Some(p.pixels.iter().flat_map(|&i| table[i as usize]).collect())
    }

    /// A button's width and height, from its first picture that is there.
    pub fn size_of(&self, b: &MenuButton) -> Option<(u16, u16)> {
        [b.chosen, b.normal, b.pressed].iter().find_map(|l| {
            let id = l.pictures?.0;
            self.pictures.iter().find(|p| p.id == id).map(|p| (p.width, p.height))
        })
    }
}

/// The buttons in a clip's file (path of an .m2ts), PID `pid`: the first composition that is whole. At most `most` bytes
/// of the file are read (0: all); None when none was found in them.
pub fn menu(files: &Files, path: &str, pid: u16, most: u64) -> Result<Option<Menu>> {
    let size = files.size(path)?;
    let end = if most > 0 { size.min(most) } else { size };
    let mut got = ButtonStream::new(path);
    let (mut at, mut buffer) = (0u64, vec![0u8; PACKET * 5120]);
    while at < end {
        let n = files.read_into(path, at, &mut buffer)?;
        for packet in buffer[..n].chunks_exact(PACKET) {
            if packet[4] != 0x47 {
                return damaged(path, format!("a packet at {:.1} MB does not begin as one", at as f64 / 1e6));
            }
            if let Some(m) = got.packet(packet, pid)? {
                return Ok(Some(m));
            }
        }
        if n < buffer.len() {
            break;
        }
        at += n as u64;
    }
    Ok(None)
}

/// Collects a button stream's segments out of a clip's packets.
struct ButtonStream<'a> {
    file: &'a str,
    /// the packets of a segment not whole yet
    data: Vec<u8>,
    running: bool,
    composition: Vec<u8>,
    head: Option<Vec<u8>>,
    whole: bool,
    palettes: Vec<Palette>,
    objects: Vec<(u16, Vec<u8>, bool)>,
}

impl<'a> ButtonStream<'a> {
    fn new(file: &'a str) -> ButtonStream<'a> {
        ButtonStream { file, data: vec![], running: false, composition: vec![], head: None, whole: false, palettes: vec![], objects: vec![] }
    }

    fn packet(&mut self, p: &[u8], pid: u16) -> Result<Option<Menu>> {
        if (p[5] as u16 & 31) << 8 | p[6] as u16 != pid || p[7] & 0x10 == 0 {
            return Ok(None);
        }
        if p[7] & 0xC0 != 0 {
            return not_known(self.file, "scrambled packets");
        }
        let from = 8 + if p[7] & 0x20 != 0 { 1 + p[8] as usize } else { 0 };
        let mut load = match p.get(from..PACKET) {
            Some(l) => l,
            None => return damaged(self.file, "a packet's head is longer than the packet"),
        };
        if p[5] & 0x40 != 0 {
            // a new packet of the stream: 00 00 01 BD, length, flags, the length of the rest of its head
            if load.len() < 9 || load[..3] != [0, 0, 1] || load.len() < 9 + load[8] as usize {
                return damaged(self.file, "the button stream's packets are broken");
            }
            load = &load[9 + load[8] as usize..];
            self.running = true;
        }
        if !self.running {
            return Ok(None);
        }
        self.data.extend_from_slice(load);
        while self.data.len() >= 3 {
            let n = 3 + u16::from_be_bytes([self.data[1], self.data[2]]) as usize;
            if self.data.len() < n {
                break;
            }
            let s: Vec<u8> = self.data.drain(..n).collect();
            if let Some(m) = self.segment(s[0], &s[3..])? {
                return Ok(Some(m));
            }
        }
        Ok(None)
    }

    fn segment(&mut self, kind: u8, d: &[u8]) -> Result<Option<Menu>> {
        let s = Part::new(self.file, "the button stream", d);
        match kind {
            // a palette: number, version, then colour, Y, Cr, Cb, opacity
            0x14 => {
                let mut colours = vec![[0; 4]; 256];
                for c in s.bytes(2, s.len().max(2) - 2)?.chunks_exact(5) {
                    colours[c[0] as usize] = [c[1], c[2], c[3], c[4]];
                }
                let id = s.u8(0)?;
                self.palettes.retain(|p| p.id != id);
                self.palettes.push(Palette { id, colours });
            }
            // a picture, in one piece or several
            0x15 => {
                let (id, flags) = (s.u16(0)?, s.u8(3)?);
                let rest = &d[4..];
                if flags & 0x80 != 0 {
                    self.objects.retain(|o| o.0 != id);
                    self.objects.push((id, rest.to_vec(), flags & 0x40 != 0));
                } else if let Some(o) = self.objects.iter_mut().find(|o| o.0 == id && !o.2) {
                    o.1.extend_from_slice(rest);
                    o.2 = flags & 0x40 != 0;
                } else {
                    return damaged(self.file, "a button's picture begins in the middle");
                }
                if self.objects.iter().map(|o| o.1.len()).sum::<usize>() > 64 << 20 {
                    return damaged(self.file, "its buttons' pictures are larger than a player can hold");
                }
            }
            // the composition: picture size, rate, number, state, then which piece this is
            0x18 => {
                let flags = s.u8(8)?;
                if flags & 0x80 != 0 {
                    self.composition.clear();
                    self.head = Some(s.bytes(0, 8)?.to_vec());
                } else if self.head.is_none() || self.whole {
                    return Ok(None); // (the rest of one whose start was not seen)
                }
                self.composition.extend_from_slice(&d[9..]);
                self.whole = flags & 0x40 != 0;
                if self.composition.len() > 1 << 24 {
                    return damaged(self.file, "its buttons are more than a player can hold");
                }
            }
            0x80 => {
                if let (Some(head), true) = (&self.head, self.whole) {
                    return self.finish(head).map(Some);
                }
            }
            // (sounds and windows of other streams have no place here)
            k => return not_known(self.file, format!("a part 0x{k:02X} of a button stream")),
        }
        Ok(None)
    }

    fn finish(&self, head: &[u8]) -> Result<Menu> {
        let c = Part::new(self.file, "a menu's buttons", &self.composition);
        let c = c.part(3, c.u24(0)? as usize, "a menu's buttons")?;
        let model = c.u8(0)?;
        let mut at = 1;
        let (mut ends, mut choose_until) = (0, 0);
        if model & 0x80 == 0 {
            let time = |at: usize| -> Result<u64> { Ok(((c.u8(at)? & 1) as u64) << 32 | c.u32(at + 1)? as u64) };
            (ends, choose_until) = (time(1)?, time(6)?);
            at = 11;
        }
        let idle = c.u24(at)?;
        let count = c.u8(at + 3)?;
        at += 4;
        let mut pages = vec![];
        for _ in 0..count {
            let (page, next) = page(&c, at)?;
            pages.push(page);
            at = next;
        }
        let mut pictures = vec![];
        let mut total = 0;
        for (id, d, whole) in &self.objects {
            let o = Part::new(self.file, "a button's picture", d);
            let (width, height) = (o.u16(3)?, o.u16(5)?);
            total += width as usize * height as usize;
            if !whole || total > 256 << 20 {
                return damaged(self.file, "a button's picture is not whole");
            }
            pictures.push(Picture { id: *id, width, height, pixels: unpack(self.file, &d[7..], width as usize, height as usize)? });
        }
        Ok(Menu {
            width: u16::from_be_bytes([head[0], head[1]]),
            height: u16::from_be_bytes([head[2], head[3]]),
            frame_rate: head[4] >> 4,
            popup: model & 0x40 != 0,
            ends,
            choose_until,
            idle,
            pages,
            palettes: self.palettes.clone(),
            pictures,
        })
    }
}

fn page(c: &Part, mut at: usize) -> Result<(Page, usize)> {
    let (id, version, prohibited) = (c.u8(at)?, c.u8(at + 1)?, c.u64(at + 2)?);
    at += 10;
    let mut effects = false;
    for _ in 0..2 {
        // windows of 9 bytes; then effects: time, palette, and pictures with their places
        at += 1 + 9 * c.u8(at)? as usize;
        let n = c.u8(at)?;
        at += 1;
        for _ in 0..n {
            effects = true;
            let pictures = c.u8(at + 4)?;
            at += 5;
            for _ in 0..pictures {
                at += if c.u8(at + 3)? & 0x80 != 0 { 16 } else { 8 };
            }
        }
    }
    let mut page = Page {
        id,
        version,
        prohibited,
        effects,
        animation: c.u8(at)?,
        choose: c.u16(at + 1)?,
        press: c.u16(at + 3)?,
        palette: c.u8(at + 5)?,
        groups: vec![],
    };
    let groups = c.u8(at + 6)?;
    at += 7;
    for _ in 0..groups {
        let mut group = Group { first: c.u16(at)?, buttons: vec![] };
        let n = c.u8(at + 2)?;
        at += 3;
        for _ in 0..n {
            let b = c.part(at, 35, "a menu's buttons")?;
            let look = |at: usize, sound: Option<usize>| -> Result<Look> {
                let (a, z) = (b.u16(at)?, b.u16(at + 2)?);
                Ok(Look {
                    pictures: (a != 0xFFFF).then_some((a, if z == 0xFFFF { a } else { z })),
                    repeat: b.u8(at + 4)? & 0x80 != 0,
                    sound: match sound {
                        Some(s) => Some(b.u8(s)?).filter(|&s| s != 0xFF),
                        None => None,
                    },
                })
            };
            let commands = b.u16(33)? as usize;
            group.buttons.push(MenuButton {
                id: b.u16(0)?,
                number: b.u16(2)?,
                auto: b.u8(4)? & 0x80 != 0,
                x: b.u16(5)?,
                y: b.u16(7)?,
                up: b.u16(9)?,
                down: b.u16(11)?,
                left: b.u16(13)?,
                right: b.u16(15)?,
                normal: look(17, None)?,
                chosen: look(23, Some(22))?,
                // (the pressed look has no byte for repeating: it is shown once, and the commands' number follows)
                pressed: Look { repeat: false, ..look(29, Some(28))? },
                commands: c.bytes(at + 35, 12 * commands)?.chunks_exact(12).map(command).collect(),
            });
            at += 35 + 12 * commands;
        }
        page.groups.push(group);
    }
    Ok((page, at))
}

/// A picture's runs taken apart: a colour, or 0 and a run (0 ends the row).
fn unpack(file: &str, d: &[u8], width: usize, height: usize) -> Result<Vec<u8>> {
    let p = Part::new(file, "a button's picture", d);
    let mut out = Vec::new();
    let mut at = 0;
    for row in 1..=height {
        loop {
            let c = p.u8(at)?;
            at += 1;
            if c != 0 {
                out.push(c);
                continue;
            }
            let v = p.u8(at)?;
            at += 1;
            if v == 0 {
                break;
            }
            let mut n = (v & 63) as usize;
            if v & 0x40 != 0 {
                n = n << 8 | p.u8(at)? as usize;
                at += 1;
            }
            let colour = if v & 0x80 != 0 {
                at += 1;
                p.u8(at - 1)?
            } else {
                0
            };
            if out.len() + n > row * width {
                return damaged(file, "a row of a button's picture is too long");
            }
            out.resize(out.len() + n, colour);
        }
        if out.len() != row * width {
            return damaged(file, "a row of a button's picture has a wrong length");
        }
    }
    Ok(out)
}

// -- the commands ----------------------------------------------------------------------------------------------------------

/// A number in a command, or the register it is taken from.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Operand {
    Number(u32),
    /// 0 to 4095, free for the disc
    General(u16),
    /// 0 to 127, the player's own
    Player(u16),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Test {
    /// a bit of one is set in the other
    Bits,
    Equal,
    NotEqual,
    AtLeast,
    MoreThan,
    AtMost,
    LessThan,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Sum {
    Move,
    Swap,
    Add,
    Subtract,
    Multiply,
    Divide,
    Remainder,
    /// 1 to the value
    Random,
    And,
    Or,
    Xor,
    SetBit,
    ClearBit,
    ShiftLeft,
    ShiftRight,
}

/// A navigation command of a movie object or a button.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Op {
    Nothing,
    /// to a command of this list, from 0
    Goto(Operand),
    Break,
    /// when it is not so, the next command is passed over
    If { test: Test, a: Operand, b: Operand },
    JumpObject(Operand),
    /// 0 is the top menu, 0xFFFF the first play
    JumpTitle(Operand),
    /// these come back with Resume
    CallObject(Operand),
    CallTitle(Operand),
    Resume,
    Play(Operand),
    PlayItem { playlist: Operand, item: Operand },
    PlayMark { playlist: Operand, mark: Operand },
    StopPlaylist,
    LinkItem(Operand),
    LinkMark(Operand),
    Set { sum: Sum, to: Operand, from: Operand },
    /// numbers from 1; None leaves it. `shown`: whether subtitles are shown after it
    Streams { audio: Option<Operand>, subtitle: Option<Operand>, shown: bool, buttons: Option<Operand>, angle: Option<Operand> },
    /// in this many seconds go to an object
    Timer { object: Operand, seconds: Operand },
    /// the chosen button's id and the page; None leaves it
    ButtonPage { button: Option<Operand>, page: Option<Operand>, without_effect: bool },
    ButtonOn(Operand),
    ButtonOff(Operand),
    PopupOff,
    StillOn,
    StillOff,
}

/// A 12-byte command, None when it is not one of these: what a player does with it is then not known.
pub fn decode(c: &[u8; 12]) -> Option<Op> {
    let (group, sub) = (c[0] >> 3 & 3, c[0] & 7);
    let (go, compare, set) = (c[1] & 15, c[2] & 15, c[3] & 31);
    let (one, two) = (u32::from_be_bytes([c[4], c[5], c[6], c[7]]), u32::from_be_bytes([c[8], c[9], c[10], c[11]]));
    let (direct_a, direct_b) = (c[1] & 0x80 != 0, c[1] & 0x40 != 0);
    let operand = |direct: bool, v: u32| -> Option<Operand> {
        match (direct, v) {
            (true, v) => Some(Operand::Number(v)),
            (_, 0..=4095) => Some(Operand::General(v as u16)),
            (_, 0x8000_0000..=0x8000_007F) => Some(Operand::Player(v as u16)),
            _ => None,
        }
    };
    let a = || operand(direct_a, one);
    let b = || operand(direct_b, two);
    Some(match (group, sub) {
        (0, 0) => match go {
            0 => Op::Nothing,
            1 => Op::Goto(a()?),
            2 => Op::Break,
            _ => return None,
        },
        (0, 1) => match go {
            0 => Op::JumpObject(a()?),
            1 => Op::JumpTitle(a()?),
            2 => Op::CallObject(a()?),
            3 => Op::CallTitle(a()?),
            4 => Op::Resume,
            _ => return None,
        },
        (0, 2) => match go {
            0 => Op::Play(a()?),
            1 => Op::PlayItem { playlist: a()?, item: b()? },
            2 => Op::PlayMark { playlist: a()?, mark: b()? },
            3 => Op::StopPlaylist,
            4 => Op::LinkItem(a()?),
            5 => Op::LinkMark(a()?),
            _ => return None,
        },
        (1, _) => {
            let test = match compare {
                1 => Test::Bits,
                2 => Test::Equal,
                3 => Test::NotEqual,
                4 => Test::AtLeast,
                5 => Test::MoreThan,
                6 => Test::AtMost,
                7 => Test::LessThan,
                _ => return None,
            };
            Op::If { test, a: a()?, b: b()? }
        }
        (2, 0) => {
            let sum = match set {
                1 => Sum::Move,
                2 => Sum::Swap,
                3 => Sum::Add,
                4 => Sum::Subtract,
                5 => Sum::Multiply,
                6 => Sum::Divide,
                7 => Sum::Remainder,
                8 => Sum::Random,
                9 => Sum::And,
                10 => Sum::Or,
                11 => Sum::Xor,
                12 => Sum::SetBit,
                13 => Sum::ClearBit,
                14 => Sum::ShiftLeft,
                15 => Sum::ShiftRight,
                _ => return None,
            };
            // (only a register can be set)
            Op::Set { sum, to: a().filter(|_| !direct_a)?, from: b()? }
        }
        (2, 1) => {
            // here a word holds two numbers, each with a bit that says it counts, or the registers they are in
            let part = |direct: bool, on: bool, v: u32| -> Option<Option<Operand>> {
                if on { operand(direct, v).map(Some) } else { Some(None) }
            };
            match set {
                1 => Op::Streams {
                    audio: part(direct_a, one >> 31 == 1, one >> 16 & 0xFFF)?,
                    subtitle: part(direct_a, one & 0x8000 != 0, one & 0xFFF)?,
                    shown: one & 0x4000 != 0,
                    buttons: part(direct_b, two >> 31 == 1, two >> 16 & 0xFFF)?,
                    angle: part(direct_b, two & 0x8000 != 0, two & 0xFFF)?,
                },
                2 => Op::Timer { object: a()?, seconds: b()? },
                3 => Op::ButtonPage {
                    button: part(direct_a, one >> 31 == 1, one & if direct_a { 0xFFFF } else { 0xFFF })?,
                    page: part(direct_b, two >> 31 == 1, two & 0xFFF)?,
                    without_effect: two >> 30 & 1 == 1,
                },
                4 => Op::ButtonOn(a()?),
                5 => Op::ButtonOff(a()?),
                7 => Op::PopupOff,
                8 => Op::StillOn,
                9 => Op::StillOff,
                _ => return None,
            }
        }
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn commands() {
        let c = |a: u32, b: u32, d: u32| {
            let w = [a.to_be_bytes(), b.to_be_bytes(), d.to_be_bytes()].concat();
            decode(&w.try_into().unwrap())
        };
        let n = Operand::Number;
        assert_eq!(c(0, 0, 0), Some(Op::Nothing));
        assert_eq!(c(0x2181_0000, 1, 0), Some(Op::JumpTitle(n(1))));
        assert_eq!(c(0x5040_0001, 5, 1), Some(Op::Set { sum: Sum::Move, to: Operand::General(5), from: n(1) }));
        assert_eq!(c(0x4840_0200, 0x8000_0004, 2), Some(Op::If { test: Test::Equal, a: Operand::Player(4), b: n(2) }));
        assert_eq!(c(0x51C0_0001, 0x8002_C001, 0),
                   Some(Op::Streams { audio: Some(n(2)), subtitle: Some(n(1)), shown: true, buttons: None, angle: None }));
        // no such operation, a register that is none, a number that cannot be set
        assert_eq!(c(0x210F_0000, 0, 0), None);
        assert_eq!(c(0x2101_0000, 0x0001_0000, 0), None);
        assert_eq!(c(0x50C0_0001, 5, 1), None);
        assert_eq!(c(0xFFFF_FFFF, u32::MAX, u32::MAX), None);
    }
}
