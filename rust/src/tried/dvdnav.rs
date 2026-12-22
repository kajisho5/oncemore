//! A DVD's navigation: the video manager and the title sets with their program chains, cells, commands, chapters,
//! streams, languages and palettes, and what a navigation pack says (the buttons of a menu above all).
//!
//! Written from the dvdinfo pages (ifo, ifo_vmg, ifo_vts, pgc, vmi, pci_pkt, dsi_pkt) and Wikibooks "Inside
//! DVD-Video". Numbers are given as the disc has them, counted from 1 where a DVD counts from 1.

use super::files::{Files, SECTOR};
use super::{damaged, no_file, words_of, Part};
use crate::errors::Result;

/// Longer than any IFO can be (its tables hold 99 titles, 999 chapters, and the address maps of 9 GB).
const MAX_IFO: u64 = 32 << 20;
/// Titles of a disc, and so of a set.
const MAX_TITLES: usize = 99;
/// Cells in all program chains of one table: more is a table that points at itself again and again.
const MAX_CELLS: usize = 500_000;

/// A playing time as an IFO writes it: hours, minutes, seconds and pictures.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PlayTime {
    pub hours: u8,
    pub minutes: u8,
    pub seconds: u8,
    pub frames: u8,
    /// pictures a second: 25, 30 (it stands for 29.97), or 0 when it is not said
    pub rate: u8,
}

impl PlayTime {
    fn read(d: &Part, at: usize) -> Result<PlayTime> {
        let b = d.bytes(at, 4)?;
        let bcd = |v: u8| (v >> 4) * 10 + (v & 15);
        Ok(PlayTime {
            hours: bcd(b[0]),
            minutes: bcd(b[1]),
            seconds: bcd(b[2]),
            frames: bcd(b[3] & 0x3F),
            rate: match b[3] >> 6 {
                1 => 25,
                3 => 30,
                _ => 0,
            },
        })
    }

    /// In pictures of its rate; None when it has none.
    pub fn pictures(&self) -> Option<i64> {
        let s = (self.hours as i64 * 60 + self.minutes as i64) * 60 + self.seconds as i64;
        (self.rate > 0).then(|| s * self.rate as i64 + self.frames as i64)
    }

    /// Real seconds: at 29.97 pictures a second an hour of this clock is 3603.6 of them.
    pub fn real_seconds(&self) -> f64 {
        match (self.rate, self.pictures()) {
            (30, Some(n)) => n as f64 * 1001.0 / 30000.0,
            (r, Some(n)) => n as f64 / r as f64,
            _ => ((self.hours as i64 * 60 + self.minutes as i64) * 60 + self.seconds as i64) as f64,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct VideoAttr {
    pub mpeg2: bool,
    /// 625 lines, 25 pictures a second; else 525 lines, 29.97
    pub pal: bool,
    pub wide: bool,
    /// a wide picture may be shown cut at the sides / with bars on a 4:3 television
    pub pan_scan: bool,
    pub letterbox: bool,
    pub width: u16,
    pub height: u16,
    pub raw: [u8; 2],
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Sound {
    Ac3,
    Mpeg1,
    Mpeg2,
    Lpcm,
    Dts,
    Other(u8),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct AudioAttr {
    pub coding: Sound,
    pub channels: u8,
    /// 48000 or 96000; 0 when the disc has another code
    pub rate: u32,
    /// LPCM: 16, 20 or 24 bits; else 0
    pub bits: u8,
    /// ISO 639-1, "" when not said
    pub lang: String,
    /// 0 not said, 1 normal, 2 for the visually impaired, 3 and 4 commentary
    pub extension: u8,
    pub raw: [u8; 8],
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SubtitleAttr {
    /// ISO 639-1, "" when not said
    pub lang: String,
    /// 0 not said, 1 normal, 2 large, 3 children, 5 to 7 captions, 9 forced, 13 to 15 commentary
    pub extension: u8,
    pub raw: [u8; 6],
}

/// The streams of one kind of picture (a manager's menus, a set's menus, a set's titles), numbered as the program
/// chains' stream tables number them.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Streams {
    pub video: VideoAttr,
    pub audio: Vec<AudioAttr>,
    pub subtitles: Vec<SubtitleAttr>,
}

/// Which stream of the VOB a subtitle track is, by the shape of the television's picture.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct SubtitleStreams {
    pub normal: u8,
    pub wide: u8,
    pub letterbox: u8,
    pub pan_scan: u8,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Cell {
    /// 0 alone; 1 the first, 2 inside, 3 the last cell of a block
    pub block_mode: u8,
    /// 1: the block is one of angles
    pub block_type: u8,
    pub seamless: bool,
    pub interleaved: bool,
    pub new_clock: bool,
    pub seamless_angle: bool,
    /// each VOBU holds its last picture
    pub vobu_still: bool,
    pub no_trick_play: bool,
    /// seconds the last picture is held: 0 none, 255 until a key
    pub still: u8,
    /// the cell command run after it, 0 none
    pub command: u8,
    pub time: PlayTime,
    /// sectors from the start of the VOBs: the first VOBU's first and the last VOBU's first and last
    pub first: u32,
    /// last sector of the first interleaved unit, 0 without
    pub first_unit_end: u32,
    pub last_vobu: u32,
    pub last: u32,
    pub vob_id: u16,
    pub cell_id: u8,
}

/// A program chain.
#[derive(Clone, Debug, PartialEq)]
pub struct Chain {
    pub time: PlayTime,
    /// the remote keys that do nothing: bit n is user operation n
    pub prohibited: u32,
    /// for each sound track the VOB's stream, None when the track is off
    pub audio: [Option<u8>; 8],
    pub subtitles: Vec<Option<SubtitleStreams>>,
    pub next: u16,
    pub previous: u16,
    pub go_up: u16,
    /// seconds the last picture of the chain is held: 0 none, 255 until a key
    pub still: u8,
    /// 0 in order; else 1 to 127 programs at random, or shuffled with bit 7
    pub playback: u8,
    /// 16 colours, each 0, Y, Cr, Cb
    pub palette: [[u8; 4]; 16],
    pub pre: Vec<[u8; 8]>,
    pub post: Vec<[u8; 8]>,
    pub cell_commands: Vec<[u8; 8]>,
    /// for each program its first cell, from 1
    pub programs: Vec<u8>,
    pub cells: Vec<Cell>,
}

impl Chain {
    /// The palette as red, green, blue.
    pub fn colours(&self) -> [[u8; 3]; 16] {
        self.palette.map(|[_, y, cr, cb]| rgb(y, cb, cr))
    }

    /// The program (from 1) a cell (from 1) is in, 0 when none is.
    pub fn program_of(&self, cell: usize) -> usize {
        self.programs.iter().take_while(|&&c| c as usize <= cell).count()
    }
}

/// Y, Cb, Cr of television (BT.601, 16 to 235) as red, green, blue
fn rgb(y: u8, cb: u8, cr: u8) -> [u8; 3] {
    let (y, cb, cr) = (1.164383 * (y as f64 - 16.0), cb as f64 - 128.0, cr as f64 - 128.0);
    [y + 1.596027 * cr, y - 0.391762 * cb - 0.812968 * cr, y + 2.017232 * cb].map(|v| v.round().clamp(0.0, 255.0) as u8)
}

#[derive(Clone, Debug, PartialEq)]
pub struct ListedChain {
    /// a title's or a menu's own entry
    pub entry: bool,
    /// a menu's kind (2 title, 3 root, 4 subtitles, 5 sound, 6 angle, 7 chapters), or a title set's title
    pub number: u8,
    pub block_mode: u8,
    /// 1: chains of a parental block
    pub block_type: u8,
    pub parental: u16,
    pub chain: Chain,
}

/// The menus of one language.
#[derive(Clone, Debug, PartialEq)]
pub struct MenuLanguage {
    pub lang: String,
    /// which menus there are: 0x80 root (a manager: title), 0x40 subtitles, 0x20 sound, 0x10 angle, 0x08 chapters
    pub exist: u8,
    pub chains: Vec<ListedChain>,
}

/// A title as players number it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Title {
    pub kind: u8,
    pub angles: u8,
    pub chapters: u16,
    pub parental: u16,
    pub set: u8,
    /// its number inside the set
    pub number: u8,
    pub first_sector: u32,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Manager {
    /// 0x10 or 0x11
    pub version: u16,
    /// bit n set: not to be played in region n + 1
    pub regions: u8,
    pub sets: u16,
    pub provider: String,
    /// sectors of the manager less one: IFO, menus and BUP
    pub last_sector: u32,
    pub last_ifo_sector: u32,
    /// where the menus' VOB starts, 0 without
    pub menu_vob: u32,
    pub first_play: Option<Chain>,
    pub titles: Vec<Title>,
    pub menus: Vec<MenuLanguage>,
    pub menu_streams: Streams,
}

/// A piece of a VOB as the address table lists it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CellPiece {
    pub vob_id: u16,
    pub cell_id: u8,
    pub first: u32,
    pub last: u32,
}

#[derive(Clone, Debug, PartialEq)]
pub struct TitleSet {
    pub number: u8,
    pub version: u16,
    /// sectors of the set less one: IFO, menus, titles and BUP
    pub last_sector: u32,
    pub last_ifo_sector: u32,
    /// where the VOBs start, 0 without
    pub menu_vob: u32,
    pub title_vob: u32,
    pub menu_streams: Streams,
    pub streams: Streams,
    /// for each title of the set its chapters: (program chain, program), from 1
    pub chapters: Vec<Vec<(u16, u16)>>,
    pub chains: Vec<ListedChain>,
    pub menus: Vec<MenuLanguage>,
    pub cells: Vec<CellPiece>,
    /// the first sector of every VOBU of the titles
    pub vobus: Vec<u32>,
    pub menu_vobus: Vec<u32>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Dvd {
    /// the folder on the disc, "VIDEO_TS"
    pub folder: String,
    pub manager: Manager,
    pub sets: Vec<TitleSet>,
    /// what was wrong and could be read all the same (the spare copy of an IFO was used)
    pub notes: Vec<String>,
}

/// Where a VOB is asked for.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Area {
    ManagerMenu,
    SetMenu(u8),
    Titles(u8),
}

/// The VOB files of one area as one run of sectors.
#[derive(Clone, Debug, PartialEq)]
pub struct Vob {
    /// path and sectors of each file
    pub files: Vec<(String, u64)>,
    pub sectors: u64,
}

/// The whole navigation of a DVD. `files.discs()` gives the folder.
pub fn read(files: &Files) -> Result<Dvd> {
    let mut notes = vec![];
    let folder = files.real("VIDEO_TS")?.unwrap_or_else(|| "VIDEO_TS".into());
    let manager = read_manager(files, &mut notes)?;
    let mut sets = vec![];
    for n in 1..=manager.sets.min(99) {
        sets.push(read_set(files, n as u8, &mut notes)?);
    }
    for (k, t) in manager.titles.iter().enumerate() {
        let there = sets.get((t.set as usize).wrapping_sub(1)).map_or(0, |s| s.chapters.len());
        if t.number == 0 || t.number as usize > there {
            return damaged("VIDEO_TS.IFO", format!("title {} is not in title set {}", k + 1, t.set));
        }
    }
    Ok(Dvd { folder, manager, sets, notes })
}

/// an IFO read, and its spare copy when it cannot be
fn with_spare<T>(files: &Files, stem: &str, notes: &mut Vec<String>, get: impl Fn(&str, &[u8]) -> Result<T>) -> Result<T> {
    let one = |name: String| -> Result<T> {
        let path = format!("VIDEO_TS/{name}");
        if !files.has(&path) {
            return no_file(&path);
        }
        get(&name, &files.whole(&path, MAX_IFO)?)
    };
    let first = match one(format!("{stem}.IFO")) {
        Ok(v) => return Ok(v),
        Err(e) => e,
    };
    match one(format!("{stem}.BUP")) {
        Ok(v) => {
            notes.push(format!("{}; its spare copy {stem}.BUP was used", words_of(&first)));
            Ok(v)
        }
        Err(_) => Err(first),
    }
}

pub fn read_manager(files: &Files, notes: &mut Vec<String>) -> Result<Manager> {
    with_spare(files, "VIDEO_TS", notes, parse_manager)
}

pub fn read_set(files: &Files, number: u8, notes: &mut Vec<String>) -> Result<TitleSet> {
    with_spare(files, &format!("VTS_{number:02}_0"), notes, |n, d| parse_set(n, d, number))
}

/// the table a sector pointer names, None when it is 0
fn table<'a>(d: &Part<'a>, pointer: usize, what: &'a str) -> Result<Option<Part<'a>>> {
    match d.u32(pointer)? as usize {
        0 => Ok(None),
        s => Ok(Some(d.from(s.saturating_mul(SECTOR as usize), what)?)),
    }
}

/// VIDEO_TS.IFO (or its copy) from its bytes; `file` is for the errors.
pub fn parse_manager(file: &str, d: &[u8]) -> Result<Manager> {
    let d = Part::new(file, "the file", d);
    if d.bytes(0, 12)? != b"DVDVIDEO-VMG" {
        return damaged(file, "it does not begin as a video manager does");
    }
    let mut titles = vec![];
    if let Some(t) = table(&d, 0xC4, "the list of titles")? {
        let n = t.u16(0)? as usize;
        if n > MAX_TITLES {
            return damaged(file, format!("it lists {n} titles, and a disc has {MAX_TITLES} at most"));
        }
        for k in 0..n {
            let e = t.part(8 + 12 * k, 12, "the list of titles")?;
            titles.push(Title {
                kind: e.u8(0)?,
                angles: e.u8(1)?,
                chapters: e.u16(2)?,
                parental: e.u16(4)?,
                set: e.u8(6)?,
                number: e.u8(7)?,
                first_sector: e.u32(8)?,
            });
        }
    }
    let first_play = match d.u32(0x84)? as usize {
        0 => None,
        at => Some(chain(&d.from(at, "the first program chain")?)?),
    };
    Ok(Manager {
        version: d.u16(0x20)?,
        regions: d.u8(0x23)?,
        sets: d.u16(0x3E)?,
        provider: text(d.bytes(0x40, 32)?),
        last_sector: d.u32(0x0C)?,
        last_ifo_sector: d.u32(0x1C)?,
        menu_vob: d.u32(0xC0)?,
        first_play,
        titles,
        menus: menus(table(&d, 0xC8, "the table of menus")?)?,
        menu_streams: streams(&d, 0x100, 1)?,
    })
}

/// VTS_nn_0.IFO (or its copy) from its bytes.
pub fn parse_set(file: &str, d: &[u8], number: u8) -> Result<TitleSet> {
    let d = Part::new(file, "the file", d);
    if d.bytes(0, 12)? != b"DVDVIDEO-VTS" {
        return damaged(file, "it does not begin as a title set does");
    }
    let Some(t) = table(&d, 0xCC, "the table of program chains")? else {
        return damaged(file, "it has no program chains");
    };
    let chains = listed(&t, 0x7F)?;
    let Some(t) = table(&d, 0xC8, "the table of chapters")? else {
        return damaged(file, "it has no table of chapters");
    };
    let chapters = chapters(&t, &chains)?;
    let mut cells = vec![];
    if let Some(t) = table(&d, 0xE0, "the table of cells")? {
        let n = (t.u32(4)? as usize + 1).saturating_sub(8) / 12;
        for k in 0..n {
            let e = t.part(8 + 12 * k, 12, "the table of cells")?;
            cells.push(CellPiece { vob_id: e.u16(0)?, cell_id: e.u8(2)?, first: e.u32(4)?, last: e.u32(8)? });
        }
    }
    let map = |pointer, what| -> Result<Vec<u32>> {
        let Some(t) = table(&d, pointer, what)? else { return Ok(vec![]) };
        let n = (t.u32(0)? as usize + 1).saturating_sub(4) / 4;
        Ok(t.bytes(4, 4 * n)?.chunks_exact(4).map(|b| u32::from_be_bytes([b[0], b[1], b[2], b[3]])).collect())
    };
    Ok(TitleSet {
        number,
        version: d.u16(0x20)?,
        last_sector: d.u32(0x0C)?,
        last_ifo_sector: d.u32(0x1C)?,
        menu_vob: d.u32(0xC0)?,
        title_vob: d.u32(0xC4)?,
        menu_streams: streams(&d, 0x100, 1)?,
        streams: streams(&d, 0x200, 32)?,
        chapters,
        chains,
        menus: menus(table(&d, 0xD0, "the table of menus")?)?,
        cells,
        vobus: map(0xE4, "the map of the titles' VOBUs")?,
        menu_vobus: map(0xDC, "the map of the menus' VOBUs")?,
    })
}

fn text(b: &[u8]) -> String {
    let end = b.iter().position(|&c| c == 0).unwrap_or(b.len());
    b[..end].iter().map(|&c| if (0x20..0x7F).contains(&c) { c as char } else { '\u{fffd}' }).collect::<String>().trim().to_string()
}

/// two small letters, else ""
fn lang(d: &Part, at: usize) -> Result<String> {
    let s = d.code(at, 2)?.to_ascii_lowercase();
    Ok(if s.bytes().all(|c| c.is_ascii_lowercase()) { s } else { String::new() })
}

fn streams(d: &Part, at: usize, most_subtitles: usize) -> Result<Streams> {
    let v = d.bytes(at, 2)?;
    let pal = v[0] >> 4 & 3 == 1;
    let (width, half) = match v[1] >> 3 & 7 {
        0 => (720, false),
        1 => (704, false),
        2 => (352, false),
        3 => (352, true),
        _ => (0, false),
    };
    let lines = if pal { 576 } else { 480 };
    let video = VideoAttr {
        mpeg2: v[0] >> 6 == 1,
        pal,
        wide: v[0] >> 2 & 3 == 3,
        pan_scan: v[0] & 2 == 0,
        letterbox: v[0] & 1 == 0,
        width,
        height: if half { lines / 2 } else { lines },
        raw: [v[0], v[1]],
    };
    let mut audio = vec![];
    for k in 0..(d.u16(at + 2)? as usize).min(8) {
        let a = d.part(at + 4 + 8 * k, 8, "the sound tracks")?;
        let b = a.bytes(0, 8)?;
        let coding = match b[0] >> 5 {
            0 => Sound::Ac3,
            2 => Sound::Mpeg1,
            3 => Sound::Mpeg2,
            4 => Sound::Lpcm,
            6 => Sound::Dts,
            k => Sound::Other(k),
        };
        audio.push(AudioAttr {
            coding,
            channels: (b[1] & 7) + 1,
            rate: match b[1] >> 4 & 3 {
                0 => 48000,
                1 => 96000,
                _ => 0,
            },
            bits: match (coding, b[1] >> 6) {
                (Sound::Lpcm, 0) => 16,
                (Sound::Lpcm, 1) => 20,
                (Sound::Lpcm, 2) => 24,
                _ => 0,
            },
            lang: if b[0] >> 2 & 3 == 1 { lang(&a, 2)? } else { String::new() },
            extension: b[5],
            raw: b.try_into().unwrap_or_default(),
        });
    }
    let mut subtitles = vec![];
    for k in 0..(d.u16(at + 0x54)? as usize).min(most_subtitles) {
        let s = d.part(at + 0x56 + 6 * k, 6, "the subtitle tracks")?;
        let b = s.bytes(0, 6)?;
        subtitles.push(SubtitleAttr {
            lang: if b[0] & 3 == 1 { lang(&s, 2)? } else { String::new() },
            extension: b[5],
            raw: b.try_into().unwrap_or_default(),
        });
    }
    Ok(Streams { video, audio, subtitles })
}

fn menus(t: Option<Part>) -> Result<Vec<MenuLanguage>> {
    let Some(t) = t else { return Ok(vec![]) };
    let mut out = vec![];
    for k in 0..t.u16(0)? as usize {
        let e = t.part(8 + 8 * k, 8, "the table of menu languages")?;
        let unit = t.from(e.u32(4)? as usize, "a language's menus")?;
        out.push(MenuLanguage { lang: lang(&e, 0)?, exist: e.u8(3)?, chains: listed(&unit, 0x0F)? });
        if out.iter().map(|m: &MenuLanguage| m.chains.iter().map(|c| c.chain.cells.len() + 1).sum::<usize>()).sum::<usize>() > MAX_CELLS {
            return damaged(t.file, "its menus have more cells than a disc can");
        }
    }
    Ok(out)
}

/// a table of program chains; `number` is the mask of the number beside the entry's mark
fn listed(t: &Part, number: u8) -> Result<Vec<ListedChain>> {
    let (mut out, mut cells) = (vec![], 0);
    for k in 0..t.u16(0)? as usize {
        let e = t.part(8 + 8 * k, 8, "the table of program chains")?;
        let c = chain(&t.from(e.u32(4)? as usize, "a program chain")?)?;
        cells += c.cells.len() + 1;
        if cells > MAX_CELLS {
            return damaged(t.file, "its program chains have more cells than a disc can");
        }
        out.push(ListedChain {
            entry: e.u8(0)? & 0x80 != 0,
            number: e.u8(0)? & number,
            block_mode: e.u8(1)? >> 6,
            block_type: e.u8(1)? >> 4 & 3,
            parental: e.u16(2)?,
            chain: c,
        });
    }
    Ok(out)
}

fn chapters(t: &Part, chains: &[ListedChain]) -> Result<Vec<Vec<(u16, u16)>>> {
    let n = t.u16(0)? as usize;
    if n > MAX_TITLES {
        return damaged(t.file, format!("it lists {n} titles, and a disc has {MAX_TITLES} at most"));
    }
    let end = t.u32(4)? as usize + 1;
    let mut starts = vec![];
    for k in 0..n {
        starts.push(t.u32(8 + 4 * k)? as usize);
    }
    let (mut out, mut total) = (vec![], 0);
    for k in 0..n {
        let (from, to) = (starts[k], starts.get(k + 1).copied().unwrap_or(end));
        let mut one = vec![];
        for at in (from..to.max(from)).step_by(4) {
            let (c, p) = (t.u16(at)?, t.u16(at + 2)?);
            let programs = chains.get((c as usize).wrapping_sub(1)).map(|c| c.chain.programs.len());
            if p == 0 || programs.is_none_or(|n| p as usize > n) {
                return damaged(t.file, format!("chapter {} of its title {} leads nowhere", one.len() + 1, k + 1));
            }
            one.push((c, p));
            total += 1;
            if total > 99 * 999 {
                return damaged(t.file, "it has more chapters than a disc can");
            }
        }
        out.push(one);
    }
    Ok(out)
}

fn chain(p: &Part) -> Result<Chain> {
    let (programs, cells) = (p.u8(2)? as usize, p.u8(3)? as usize);
    let mut audio = [None; 8];
    for (k, a) in audio.iter_mut().enumerate() {
        let v = p.u8(0x0C + 2 * k)?;
        *a = (v & 0x80 != 0).then_some(v & 7);
    }
    let mut subtitles = vec![];
    for k in 0..32 {
        let v = p.bytes(0x1C + 4 * k, 4)?;
        subtitles.push((v[0] & 0x80 != 0).then_some(SubtitleStreams {
            normal: v[0] & 31,
            wide: v[1] & 31,
            letterbox: v[2] & 31,
            pan_scan: v[3] & 31,
        }));
    }
    let mut palette = [[0; 4]; 16];
    for (k, c) in palette.iter_mut().enumerate() {
        c.copy_from_slice(p.bytes(0xA4 + 4 * k, 4)?);
    }
    let (commands, map) = (p.u16(0xE4)? as usize, p.u16(0xE6)? as usize);
    let (playback, position) = (p.u16(0xE8)? as usize, p.u16(0xEA)? as usize);
    let (mut pre, mut post, mut after) = (vec![], vec![], vec![]);
    if commands != 0 {
        let t = p.from(commands, "a program chain's commands")?;
        let counts = [t.u16(0)? as usize, t.u16(2)? as usize, t.u16(4)? as usize];
        let mut at = 8;
        for (list, n) in [&mut pre, &mut post, &mut after].into_iter().zip(counts) {
            for c in t.bytes(at, 8 * n)?.chunks_exact(8) {
                list.push([c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7]]);
            }
            at += 8 * n;
        }
    }
    let mut firsts = vec![];
    if programs > 0 {
        if map == 0 {
            return damaged(p.file, "a program chain has no map of its programs");
        }
        firsts = p.bytes(map, programs)?.to_vec();
        if firsts.iter().any(|&c| c == 0 || c as usize > cells) || firsts.windows(2).any(|w| w[0] >= w[1]) {
            return damaged(p.file, "a program chain's programs do not follow its cells");
        }
    }
    let mut list = vec![];
    if cells > 0 {
        if playback == 0 {
            return damaged(p.file, "a program chain does not say where its cells are");
        }
        for k in 0..cells {
            let c = p.part(playback + 24 * k, 24, "a program chain's cells")?;
            let b = c.bytes(0, 4)?;
            let (vob_id, cell_id) = match position {
                0 => (0, 0),
                at => (p.u16(at + 4 * k)?, p.u8(at + 4 * k + 3)?),
            };
            list.push(Cell {
                block_mode: b[0] >> 6,
                block_type: b[0] >> 4 & 3,
                seamless: b[0] & 8 != 0,
                interleaved: b[0] & 4 != 0,
                new_clock: b[0] & 2 != 0,
                seamless_angle: b[0] & 1 != 0,
                vobu_still: b[1] & 0x80 != 0,
                no_trick_play: b[1] & 0x40 != 0,
                still: b[2],
                command: b[3],
                time: PlayTime::read(&c, 4)?,
                first: c.u32(8)?,
                first_unit_end: c.u32(12)?,
                last_vobu: c.u32(16)?,
                last: c.u32(20)?,
                vob_id,
                cell_id,
            });
        }
    }
    Ok(Chain {
        time: PlayTime::read(p, 4)?,
        prohibited: p.u32(8)?,
        audio,
        subtitles,
        next: p.u16(0x9C)?,
        previous: p.u16(0x9E)?,
        go_up: p.u16(0xA0)?,
        still: p.u8(0xA2)?,
        playback: p.u8(0xA3)?,
        palette,
        pre,
        post,
        cell_commands: after,
        programs: firsts,
        cells: list,
    })
}

// -- the VOBs and their navigation packs --------------------------------------------------------------------------------

/// The VOB files of an area, None when there are none.
pub fn vob(files: &Files, area: Area) -> Result<Option<Vob>> {
    let names: Vec<String> = match area {
        Area::ManagerMenu => vec!["VIDEO_TS/VIDEO_TS.VOB".into()],
        Area::SetMenu(n) => vec![format!("VIDEO_TS/VTS_{n:02}_0.VOB")],
        Area::Titles(n) => (1..10).map(|k| format!("VIDEO_TS/VTS_{n:02}_{k}.VOB")).collect(),
    };
    let (mut list, mut sectors) = (vec![], 0);
    for n in names {
        let Some(real) = files.real(&n)? else { break };
        let size = files.size(&real)?;
        // (a file that ends inside a pack: what is left of it is no pack)
        list.push((real, size / SECTOR));
        sectors += size / SECTOR;
        if size % SECTOR != 0 {
            break;
        }
    }
    Ok((!list.is_empty()).then_some(Vob { files: list, sectors }))
}

impl Vob {
    /// `n` packs from sector `first` (fewer only at the end), across the files.
    pub fn read(&self, files: &Files, first: u64, n: usize) -> Result<Vec<u8>> {
        let mut out = vec![];
        let (mut skip, mut left) = (first, n as u64);
        for (name, sectors) in &self.files {
            if skip >= *sectors {
                skip -= sectors;
                continue;
            }
            let take = left.min(sectors - skip);
            let got = files.read(name, skip * SECTOR, (take * SECTOR) as usize)?;
            if got.len() as u64 != take * SECTOR {
                return damaged(name, "it became shorter while it was read");
            }
            out.extend(got);
            (left, skip) = (left - take, 0);
            if left == 0 {
                break;
            }
        }
        Ok(out)
    }

    /// The navigation pack in a sector; `disc_damaged` when there is none.
    pub fn nav(&self, files: &Files, sector: u32) -> Result<Nav> {
        let name = self.files.first().map_or("", |f| f.0.as_str());
        let d = self.read(files, sector as u64, 1)?;
        match nav(name, &d)? {
            Some(n) => Ok(n),
            None => damaged(name, format!("there is no navigation pack in sector {sector}")),
        }
    }
}

/// A button as a navigation pack gives it, in pixels of the picture, both ends in it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Button {
    /// which of the highlight's three colour sets, 0 for none
    pub colours: u8,
    pub left: u16,
    pub right: u16,
    pub top: u16,
    pub bottom: u16,
    /// pressed as soon as it is chosen
    pub auto: bool,
    /// the buttons the arrow keys go to; 0 stays
    pub up: u8,
    pub down: u8,
    pub left_to: u8,
    pub right_to: u8,
    pub command: [u8; 8],
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Highlight {
    /// 1 new here, 2 the same as in the pack before, 3 the same but for the commands
    pub status: u8,
    /// from when to when, 90 kHz; the end 0xFFFFFFFF is never
    pub start: u32,
    pub end: u32,
    pub choose_until: u32,
    /// the buttons are written this many times, for other shapes of picture (0 counts as 1)
    pub groups: u8,
    /// for each group: bit 0 wide, bit 1 letterbox, bit 2 pan and scan; 0 a 4:3 picture
    pub shapes: [u8; 3],
    /// the number keys: button = number - offset
    pub offset: u8,
    pub by_number: u8,
    /// the button chosen when the menu comes, 0 leaves it
    pub choose: u8,
    /// the button pressed when the time is over, 0 none
    pub press: u8,
    /// for colour set 1 to 3: when chosen and when pressed, each colour 3 to 0 then contrast 3 to 0, four bits each
    pub colours: [[u32; 2]; 3],
    /// the first group's buttons
    pub buttons: Vec<Button>,
}

/// A navigation pack: its place, its keys, its highlight.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Nav {
    /// its sector from the start of its VOBs
    pub sector: u32,
    pub prohibited: u32,
    /// of the VOBU's pictures, 90 kHz
    pub start: u32,
    pub end: u32,
    /// for angle changes that are not seamless: where each angle's VOBU is, as written
    pub angles: [u32; 9],
    pub highlight: Option<Highlight>,
    pub vob_id: u16,
    pub cell_id: u8,
    /// sectors from this pack to the VOBU's last
    pub vobu_end: u32,
    /// sectors on to the next and back to the VOBU before in the cell; None when there is none
    pub next: Option<u32>,
    pub previous: Option<u32>,
}

/// The navigation pack in 2048 bytes, None when the pack is another one.
pub fn nav(file: &str, pack: &[u8]) -> Result<Option<Nav>> {
    let d = Part::new(file, "a navigation pack", pack);
    if pack.len() < SECTOR as usize || pack[..4] != [0, 0, 1, 0xBA] {
        return Ok(None);
    }
    // (pack header 14 bytes, system header 24, then the two private packets with a byte for their number)
    if pack[0x26..0x2A] != [0, 0, 1, 0xBF] || pack[0x2C] != 0 || pack[0x400..0x404] != [0, 0, 1, 0xBF] || pack[0x406] != 1 {
        return Ok(None);
    }
    let pci = d.part(0x2D, 0x3D3, "a navigation pack")?;
    let dsi = d.part(0x407, 0x3F9, "a navigation pack")?;
    let mut angles = [0; 9];
    for (k, a) in angles.iter_mut().enumerate() {
        *a = pci.u32(0x3C + 4 * k)?;
    }
    let step = |at| -> Result<Option<u32>> { Ok(Some(dsi.u32(at)? & 0x3FFF_FFFF).filter(|&v| v != 0x3FFF_FFFF)) };
    // the search table: 1 + 19 places on, the next VOBU, the one before, 19 + 1 places back
    let search = 0x20 + 0x94 + 0x36;
    Ok(Some(Nav {
        sector: pci.u32(0)?,
        prohibited: pci.u32(8)?,
        start: pci.u32(12)?,
        end: pci.u32(16)?,
        angles,
        highlight: highlight(&pci.part(0x60, 0x2B6, "a navigation pack's buttons")?)?,
        vob_id: dsi.u16(0x18)?,
        cell_id: dsi.u8(0x1B)?,
        vobu_end: dsi.u32(8)?,
        next: step(search + 4 * 20)?,
        previous: step(search + 4 * 21)?,
    }))
}

fn highlight(h: &Part) -> Result<Option<Highlight>> {
    let status = (h.u16(0)? & 3) as u8;
    if status == 0 {
        return Ok(None);
    }
    let mode = h.u16(14)?;
    let (groups, count) = ((mode >> 12 & 3) as u8, h.u8(17)? as usize);
    // the 36 places are shared out between the groups
    if count > 36 / groups.max(1) as usize {
        return damaged(h.file, format!("a menu says it has {count} buttons"));
    }
    let mut colours = [[0; 2]; 3];
    for (k, c) in colours.iter_mut().enumerate() {
        *c = [h.u32(22 + 8 * k)?, h.u32(26 + 8 * k)?];
    }
    let mut buttons = vec![];
    for k in 0..count {
        let b = h.bytes(46 + 18 * k, 18)?;
        let pair = |a: u8, m: u8, z: u8| {
            (((a & 0x3F) as u16) << 4 | (m >> 4) as u16, ((m & 3) as u16) << 8 | z as u16)
        };
        let ((left, right), (top, bottom)) = (pair(b[0], b[1], b[2]), pair(b[3], b[4], b[5]));
        buttons.push(Button {
            colours: b[0] >> 6,
            left,
            right,
            top,
            bottom,
            auto: b[3] >> 6 != 0,
            up: b[6] & 63,
            down: b[7] & 63,
            left_to: b[8] & 63,
            right_to: b[9] & 63,
            command: [b[10], b[11], b[12], b[13], b[14], b[15], b[16], b[17]],
        });
    }
    Ok(Some(Highlight {
        status,
        start: h.u32(2)?,
        end: h.u32(6)?,
        choose_until: h.u32(10)?,
        groups,
        shapes: [(mode >> 8 & 7) as u8, (mode >> 4 & 7) as u8, (mode & 7) as u8],
        offset: h.u8(16)?,
        by_number: h.u8(18)?,
        choose: h.u8(20)?,
        press: h.u8(21)?,
        colours,
        buttons,
    }))
}

impl Dvd {
    pub fn set(&self, number: u8) -> Option<&TitleSet> {
        self.sets.iter().find(|s| s.number == number)
    }

    /// The program chains of an area: a set's titles', or the menus' of a language (the first when it is not there).
    pub fn chains(&self, area: Area, lang: &str) -> &[ListedChain] {
        let menus = match area {
            Area::Titles(n) => return self.set(n).map_or(&[], |s| &s.chains),
            Area::ManagerMenu => &self.manager.menus,
            Area::SetMenu(n) => match self.set(n) {
                Some(s) => &s.menus,
                None => return &[],
            },
        };
        menus.iter().find(|m| m.lang == lang).or_else(|| menus.first()).map_or(&[], |m| &m.chains)
    }
}

/// The first navigation pack with buttons in a chain's cells, with its cell (from 1). A menu's buttons may come only
/// after its opening pictures, so the packs are followed from one to the next, `most` of them (0: all).
pub fn buttons(files: &Files, vob: &Vob, chain: &Chain, most: usize) -> Result<Option<(usize, Nav)>> {
    let mut seen = 0usize;
    for (k, c) in chain.cells.iter().enumerate() {
        let mut at = c.first;
        loop {
            let n = vob.nav(files, at)?;
            let step = n.next;
            if n.highlight.as_ref().is_some_and(|h| !h.buttons.is_empty()) {
                return Ok(Some((k + 1, n)));
            }
            seen += 1;
            if most > 0 && seen >= most {
                return Ok(None);
            }
            match step.and_then(|s| at.checked_add(s)) {
                Some(next) if next > at && next <= c.last_vobu => at = next,
                _ => break,
            }
        }
    }
    Ok(None)
}

// -- the commands ----------------------------------------------------------------------------------------------------------

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Register {
    General(u8),
    System(u8),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Value {
    Number(u16),
    Register(Register),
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
pub struct Condition {
    pub test: Test,
    pub a: Register,
    pub b: Value,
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
}

/// What a command puts into registers.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Set {
    Register { sum: Sum, to: u8, from: Value },
    /// tracks from 0 (a subtitle track with 64 added is shown); None leaves it
    Streams { audio: Option<Value>, subtitle: Option<Value>, angle: Option<Value> },
    /// in this many seconds go to a title's chain of this number
    Timer { seconds: Value, chain: u16 },
    /// a register given a value, and whether it counts seconds from now on
    Counter { to: u8, from: Value, counts: bool },
    Karaoke(Value),
    /// the chosen button, its number times 1024
    Button(Value),
}

/// Where a command goes. A button is the one chosen there, 0 leaves it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Go {
    Line(u8),
    /// leave these commands
    Break,
    /// ask for a parental level, and go to a line when it is given
    Parental { level: u8, line: u8 },
    Stop,
    /// a title of the disc
    Title(u8),
    /// a title of this set
    SetTitle(u8),
    SetChapter { title: u8, chapter: u16 },
    FirstPlay,
    ManagerMenu(u8),
    ManagerChain(u16),
    SetMenu { set: u8, title: u8, menu: u8 },
    /// these come back with Resume, to `cell` (0: the cell it left)
    CallFirstPlay { cell: u8 },
    CallManagerMenu { menu: u8, cell: u8 },
    CallManagerChain { chain: u16, cell: u8 },
    CallSetMenu { menu: u8, cell: u8 },
    // within the program chains of this area
    ThisCell { button: u8 },
    NextCell { button: u8 },
    PreviousCell { button: u8 },
    ThisProgram { button: u8 },
    NextProgram { button: u8 },
    PreviousProgram { button: u8 },
    ThisChain { button: u8 },
    NextChain { button: u8 },
    PreviousChain { button: u8 },
    UpChain { button: u8 },
    /// on to the commands after the chain
    ChainEnd { button: u8 },
    Resume { button: u8 },
    /// nothing but the button
    Stay { button: u8 },
    Chain(u16),
    Chapter { chapter: u16, button: u8 },
    Program { program: u8, button: u8 },
    Cell { cell: u8, button: u8 },
}

/// What a command's condition is for.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum When {
    /// for all of it
    All,
    /// the setting is always done, only the going depends on it
    Go,
    /// the going is always done, only the setting depends on it
    Set,
}

/// A command taken apart: if the condition holds, set, then go.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Command {
    pub condition: Option<Condition>,
    pub when: When,
    pub set: Option<Set>,
    pub go: Option<Go>,
}

/// A command as vmi.html describes it, None when it is none of those: a player's answer to it is then not known.
/// Bits the page calls reserved are not looked at.
pub fn decode(c: &[u8; 8]) -> Option<Command> {
    let word = |k: usize| u16::from_be_bytes([c[k], c[k + 1]]);
    let register = |v: u8| match v {
        0..=15 => Some(Register::General(v)),
        0x80..=0x97 => Some(Register::System(v - 0x80)),
        _ => None,
    };
    let value = |number: bool, at: usize, one: usize| {
        if number { Some(Value::Number(word(at))) } else { register(c[one]).map(Value::Register) }
    };
    let test = match c[1] >> 4 & 7 {
        0 => None,
        1 => Some(Test::Bits),
        2 => Some(Test::Equal),
        3 => Some(Test::NotEqual),
        4 => Some(Test::AtLeast),
        5 => Some(Test::MoreThan),
        6 => Some(Test::AtMost),
        _ => Some(Test::LessThan),
    };
    let compared = c[1] & 0x80 != 0;
    // a condition of a register and a number or a second register; the outer None is a command not known
    let condition = |a: u8, b: Option<Value>| -> Option<Option<Condition>> {
        match test {
            None => Some(None),
            Some(test) => Some(Some(Condition { test, a: register(a)?, b: b? })),
        }
    };
    let direct = c[0] & 0x10 != 0;
    let sum = || {
        Some(match c[0] & 15 {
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
            _ => return None,
        })
    };
    let all = |condition, set, go| Some(Command { condition, when: When::All, set, go });
    match c[0] >> 5 {
        0 => {
            let go = match c[1] & 15 {
                0 => None,
                1 => Some(Go::Line(c[7])),
                2 => Some(Go::Break),
                3 => Some(Go::Parental { level: c[6] & 15, line: c[7] }),
                _ => return None,
            };
            all(condition(c[3], value(compared, 4, 5))?, None, go)
        }
        1 if !direct => {
            let go = link(c)?;
            all(condition(c[3], value(compared, 4, 5))?, None, go)
        }
        1 => {
            let menu = c[5] & 15;
            let chain = word(2) & 0x7FFF;
            let go = match (c[1] & 15, c[5] >> 6) {
                (0, _) => None,
                (1, _) => Some(Go::Stop),
                (2, _) => Some(Go::Title(c[5] & 0x7F)),
                (3, _) => Some(Go::SetTitle(c[5] & 0x7F)),
                (5, _) => Some(Go::SetChapter { title: c[5] & 0x7F, chapter: word(2) & 0x3FF }),
                (6, 0) => Some(Go::FirstPlay),
                (6, 1) => Some(Go::ManagerMenu(menu)),
                (6, 2) => Some(Go::SetMenu { set: c[4], title: c[3], menu }),
                (6, _) => Some(Go::ManagerChain(chain)),
                (8, 0) => Some(Go::CallFirstPlay { cell: c[4] }),
                (8, 1) => Some(Go::CallManagerMenu { menu, cell: c[4] }),
                (8, 2) => Some(Go::CallSetMenu { menu, cell: c[4] }),
                (8, _) => Some(Go::CallManagerChain { chain, cell: c[4] }),
                _ => return None,
            };
            // (two registers only: the other bytes are the target)
            if compared && test.is_some() {
                return None;
            }
            all(condition(c[6], value(false, 0, 7))?, None, go)
        }
        2 => {
            let general = |v: u8| Value::Register(Register::General(v & 15));
            let from = |at: usize| if direct { Value::Number(word(at)) } else { general(c[at + 1]) };
            let set = match c[0] & 15 {
                0 => None,
                1 => {
                    let one = |v: u8| (v & 0x80 != 0).then(|| if direct { Value::Number(v as u16 & 0x7F) } else { general(v) });
                    Some(Set::Streams { audio: one(c[3]), subtitle: one(c[4]), angle: one(c[5]) })
                }
                2 => Some(Set::Timer { seconds: from(2), chain: word(4) & 0x7FFF }),
                3 => Some(Set::Counter { to: c[5] & 15, from: from(2), counts: c[5] & 0x80 != 0 }),
                4 => Some(Set::Karaoke(from(4))),
                6 => Some(Set::Button(from(4))),
                _ => return None,
            };
            let go = link(c)?;
            // (the condition and the link would stand in the same bytes)
            if test.is_some() && (go.is_some() || compared) {
                return None;
            }
            all(condition(c[6], value(false, 0, 7))?, set, go)
        }
        3 => {
            if c[3] > 15 {
                return None;
            }
            let set = match c[0] & 15 {
                0 => None,
                _ => Some(Set::Register { sum: sum()?, to: c[3], from: value(direct, 4, 5)? }),
            };
            let go = link(c)?;
            if test.is_some() && go.is_some() {
                return None;
            }
            all(condition(c[2], value(compared, 6, 7))?, set, go)
        }
        _ => None,
    }
}

/// a command's link within its area; the outer None is one that is not known
fn link(c: &[u8; 8]) -> Option<Option<Go>> {
    let (last, button) = (u16::from_be_bytes([c[6], c[7]]), c[6] >> 2);
    Some(Some(match c[1] & 15 {
        0 => return Some(None),
        1 => return subset(c[7] & 31, button).map(Some),
        4 => Go::Chain(last & 0x7FFF),
        5 => Go::Chapter { chapter: last & 0x3FF, button },
        6 => Go::Program { program: c[7] & 0x7F, button },
        7 => Go::Cell { cell: c[7], button },
        _ => return None,
    }))
}

fn subset(n: u8, button: u8) -> Option<Go> {
    Some(match n {
        0 => Go::Stay { button },
        1 => Go::ThisCell { button },
        2 => Go::NextCell { button },
        3 => Go::PreviousCell { button },
        5 => Go::ThisProgram { button },
        6 => Go::NextProgram { button },
        7 => Go::PreviousProgram { button },
        9 => Go::ThisChain { button },
        10 => Go::NextChain { button },
        11 => Go::PreviousChain { button },
        12 => Go::UpChain { button },
        13 => Go::ChainEnd { button },
        16 => Go::Resume { button },
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn commands() {
        let c = |h: u64| decode(&h.to_be_bytes());
        let go = |g| Some(Command { condition: None, when: When::All, set: None, go: Some(g) });
        assert_eq!(c(0), Some(Command { condition: None, when: When::All, set: None, go: None }));
        assert_eq!(c(0x3005_0003_0001_0000), go(Go::SetChapter { title: 1, chapter: 3 }));
        assert_eq!(c(0x2001_0000_0000_0810), go(Go::Resume { button: 2 }));
        assert_eq!(c(0x3006_0001_0183_0000), go(Go::SetMenu { set: 1, title: 1, menu: 3 }));
        let got = c(0x20E4_0006_0001_0001).unwrap();
        assert_eq!(got.condition, Some(Condition { test: Test::AtMost, a: Register::General(6), b: Value::Number(1) }));
        assert_eq!(got.go, Some(Go::Chain(1)));
        assert_eq!(c(0x5100_0081_C000_0000).unwrap().set,
                   Some(Set::Streams { audio: Some(Value::Number(1)), subtitle: Some(Value::Number(64)), angle: None }));
        // the compressed forms, a register that is none, a link that is none
        for unknown in [0x8000_0000_0000_0000, 0xFFFF_FFFF_FFFF_FFFF, 0x00A1_0030_0001_0001, 0x2003_0000_0000_0001, 0x7F00_0000_0001_0000] {
            assert_eq!(c(unknown), None, "{unknown:016x}");
        }
    }

    #[test]
    fn a_list_of_too_many_titles_is_damage() {
        // the smallest manager: its list of titles in the second sector
        let mut d = vec![0u8; 3 * 2048];
        d[..12].copy_from_slice(b"DVDVIDEO-VMG");
        d[0xC7] = 1;
        assert!(parse_manager("x", &d).unwrap().titles.is_empty());
        d[2048..2050].copy_from_slice(&99u16.to_be_bytes());
        assert_eq!(parse_manager("x", &d).unwrap().titles.len(), 99);
        d[2048..2050].copy_from_slice(&256u16.to_be_bytes());
        assert_eq!(super::super::code_of(&parse_manager("x", &d).unwrap_err()), "disc_damaged");
    }

    #[test]
    fn times() {
        let t = |b: [u8; 4]| PlayTime::read(&Part::new("x", "a time", &b), 0).unwrap();
        assert_eq!(t([0x01, 0x02, 0x03, 0x44]).pictures(), Some(3723 * 25 + 4));
        assert!((t([0x01, 0, 0, 0xC0]).real_seconds() - 3603.6).abs() < 1e-9);
        assert_eq!(t([0, 0, 1, 0]).pictures(), None);
        assert!(PlayTime::read(&Part::new("x", "a time", &[0; 3]), 0).is_err());
    }
}
