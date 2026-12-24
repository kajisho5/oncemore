//! The parts of oncemore.author that the project's checks use: which of a
//! DVD's player registers the navigation takes, and which it leaves to the
//! resume flag, the end-action override, the last menu, a link's button
//! and the scripts' variables; and the chapters end actions go to.

use crate::errors::{value_error, Result};
use crate::json::Json;
use crate::model::{action, Action, Button, Menu, PlaylistItem, Project, Title};
use crate::navscript;

pub const NAV_REG: &str = "g1";
pub const PLAYALL_REG: &str = "g2";
pub const MENUKEY_REG: &str = "g3";
pub const LOOP_REG: &str = "g4";
pub const STATE_REG: &str = "g0";
pub const ITEM_END_REG: &str = "g12";

/// The register remembering a menu's last button, or None.
pub fn button_reg(m: &Menu) -> Option<String> {
    if m.remember_button.truthy() && m.number <= 7 {
        Some(format!("g{}", 4 + m.number))
    } else {
        None
    }
}

/// The registers the navigation leaves free, in the order they are handed out.
pub fn free_regs(p: &Project) -> Result<Vec<String>> {
    let mut used: Vec<String> = vec![NAV_REG.into()];
    if p.uses_playlists() {
        used.push(STATE_REG.into());
        used.push(ITEM_END_REG.into());
    }
    if p.uses_playall()? {
        used.push(PLAYALL_REG.into());
    }
    if p.uses_remote_menu() {
        used.push(MENUKEY_REG.into());
    }
    if p.menus.iter().any(|m| !matches!(m.loop_, Json::Null)) {
        used.push(LOOP_REG.into());
    }
    used.extend(p.menus.iter().filter_map(button_reg));
    Ok([12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 0]
        .iter()
        .map(|n| format!("g{n}"))
        .filter(|r| !used.contains(r))
        .collect())
}

fn nth(free: Vec<String>, k: usize) -> Option<String> {
    free.into_iter().nth(k)
}

pub fn resume_reg(p: &Project) -> Result<Option<String>> {
    if !p.uses_resume() {
        return Ok(None);
    }
    Ok(nth(free_regs(p)?, 0))
}

pub fn override_reg(p: &Project) -> Result<Option<String>> {
    if p.overrides().is_empty() {
        return Ok(None);
    }
    Ok(nth(free_regs(p)?, p.uses_resume() as usize))
}

pub fn last_menu_reg(p: &Project) -> Result<Option<String>> {
    if !p.uses_last_menu()? {
        return Ok(None);
    }
    let k = p.uses_resume() as usize + !p.overrides().is_empty() as usize;
    Ok(nth(free_regs(p)?, k))
}

pub fn entry_reg(p: &Project) -> Result<Option<String>> {
    if p.entry_buttons()?.is_empty() {
        return Ok(None);
    }
    let k = p.uses_resume() as usize + !p.overrides().is_empty() as usize + p.uses_last_menu()? as usize;
    Ok(nth(free_regs(p)?, k))
}

/// {variable: register} for the scripts, or ValueError when too few are free.
pub fn script_registers(p: &Project) -> Result<Vec<(String, String)>> {
    let mut names: Vec<String> = Vec::new();
    for (_, stmts) in &p.scripts {
        for v in navscript::variables(stmts) {
            if !names.contains(&v) {
                names.push(v);
            }
        }
    }
    let k = p.uses_resume() as usize
        + !p.overrides().is_empty() as usize
        + p.uses_last_menu()? as usize
        + !p.entry_buttons()?.is_empty() as usize;
    let free: Vec<String> = free_regs(p)?.into_iter().skip(k).collect();
    if names.len() > free.len() {
        let list: Vec<String> = names.iter().map(|n| format!("${n}")).collect();
        return value_error(format!(
            "the scripts use {} variables ({}) and this disc leaves {} player registers free (fewer menus that remember their last button would free more)",
            names.len(),
            list.join(", "),
            free.len()
        ));
    }
    Ok(names.into_iter().zip(free).collect())
}

/// (title id, chapter) that end actions, overrides and buttons over
/// titles go to, chapter 2 and later, once each in order.
pub fn end_chapters(p: &Project) -> Result<Vec<(String, Json)>> {
    let mut ends: Vec<String> = p.titles.iter().map(|t| t.end_action.clone()).collect();
    ends.extend(p.playlists.iter().map(|x| x.end_action.clone()));
    ends.extend(p.overrides());
    for t in &p.titles {
        ends.extend(t.buttons.iter().map(|b| b.action.clone()));
    }
    let mut out: Vec<(String, Json)> = Vec::new();
    for e in &ends {
        for a in p.plays(Some(e)).into_iter().flatten() {
            let x = action(&a)?;
            if x.kind == "chapter" && crate::py::json_lt(&Json::Int(1), &x.num) {
                let tid = x.target.unwrap_or_default();
                if !out
                    .iter()
                    .any(|(t, n)| *t == tid && crate::json::py_eq(n, &x.num))
                {
                    out.push((tid, x.num));
                }
            }
        }
    }
    Ok(out)
}

// -- the command text (author.py's dvdauthor language and its XML) -------------------

pub const PLAYLIST_ROUTE: i64 = 1000;
pub const CHAPTER_ROUTE: i64 = 2000;

/// f"{reg}" of a register that may be None.
fn r(reg: &Option<String>) -> String {
    reg.clone().unwrap_or_else(|| "None".into())
}

fn none_attr<T>(attr: &str) -> Result<T> {
    crate::errors::raise(
        "AttributeError",
        format!("'NoneType' object has no attribute '{attr}'"),
    )
}

fn not_in_list<T>(v: &Json) -> Result<T> {
    value_error(format!("{} is not in list", v.repr()))
}

/// `a + k` of a number as Python adds it (an int, a float or a bool).
pub fn add(a: &Json, k: i64) -> Result<Json> {
    Ok(match a {
        Json::Int(i) => match i.checked_add(k) {
            Some(v) => Json::Int(v),
            None => return crate::errors::raise("NotPorted", "an int past 64 bits"),
        },
        Json::Bool(b) => Json::Int(*b as i64 + k),
        Json::Float(x) => Json::Float(x + k as f64),
        Json::Big(_) => return crate::errors::raise("NotPorted", "an int past 64 bits"),
        other => {
            let (op, k2) = if k < 0 { ("-", -k) } else { ("+", k) };
            let _ = k2;
            return crate::errors::raise(
                "TypeError",
                format!(
                    "unsupported operand type(s) for {op}: '{}' and 'int'",
                    other.class()
                ),
            );
        }
    })
}

fn menu_of<'a>(p: &'a Project, mid: &str) -> Result<&'a Menu> {
    match p.menu(mid) {
        Some(m) => Ok(m),
        None => none_attr("number"),
    }
}

fn title_of<'a>(p: &'a Project, tid: &str, attr: &str) -> Result<&'a Title> {
    match p.title(tid) {
        Some(t) => Ok(t),
        None => none_attr(attr),
    }
}

fn first_title(p: &Project) -> Result<&Title> {
    match p.titles.first() {
        Some(t) => Ok(t),
        None => crate::errors::raise("IndexError", "list index out of range"),
    }
}

fn script_of<'a>(p: &'a Project, sid: &str) -> Result<&'a Vec<navscript::Stmt>> {
    match p.script(sid) {
        Some(s) => Ok(s),
        None => crate::errors::key_error(&Json::str(sid)),
    }
}

/// Script `sid` in dvdauthor's language, its plays written by `play`.
fn script(p: &Project, sid: &str, play: &dyn Fn(&str) -> Result<String>) -> Result<String> {
    let stmts = script_of(p, sid)?;
    let regs = script_registers(p)?;
    navscript::expand(stmts, &regs, play)
}

/// Commands before a jump to menu `mid` that highlight `button` there.
fn entry(p: &Project, mid: &str, button: &Json) -> Result<String> {
    if !button.truthy() {
        return Ok(String::new());
    }
    let m = match p.menu(mid) {
        Some(m) => m,
        None => return none_attr("buttons"),
    };
    let k = match m.buttons.iter().position(|b| Json::str(&b.id) == *button) {
        Some(k) => k as i64,
        None => return not_in_list(button),
    };
    Ok(format!("{} = {}; ", r(&entry_reg(p)?), (k + 1) * 1024))
}

fn no_override(p: &Project) -> Result<String> {
    Ok(if p.overrides().is_empty() {
        String::new()
    } else {
        format!("{} = 0; ", r(&override_reg(p)?))
    })
}

fn single(p: &Project) -> Result<String> {
    let mut cmd = if p.uses_playall()? {
        format!("{PLAYALL_REG} = 0; ")
    } else {
        String::new()
    };
    cmd += &no_override(p)?;
    if p.uses_playlists() {
        cmd += &format!("{STATE_REG} = 0; {ITEM_END_REG} = 0; ");
    }
    Ok(cmd)
}

/// (state, playlist index, item index) of every playlist item, states from 1.
pub fn playlist_states(p: &Project) -> Vec<(i64, usize, usize)> {
    let mut out = Vec::new();
    for (k, pl) in p.playlists.iter().enumerate() {
        for i in 0..pl.items.len() {
            out.push((out.len() as i64 + 1, k, i));
        }
    }
    out
}

fn item_of<'a>(p: &'a Project, s: &(i64, usize, usize)) -> &'a PlaylistItem {
    &p.playlists[s.1].items[s.2]
}

fn item_jump(p: &Project, item: &PlaylistItem, domain: &str, ts: i64) -> Result<String> {
    let t = title_of(p, &item.title_id, "titleset")?;
    let chap = if item.first > 1 {
        format!(" chapter {}", item.first)
    } else {
        String::new()
    };
    if domain == "vmgm" {
        return Ok(format!("jump titleset {} title {}{chap};", t.titleset, t.number));
    }
    Ok(format!("jump {}{chap};", title_ref(p, &t.id, ts)?))
}

fn item_start(state: i64, item: &PlaylistItem) -> String {
    format!(
        "{STATE_REG} = {state}; {ITEM_END_REG} = {}; ",
        item.last.unwrap_or(0)
    )
}

fn stop_iteration<T>() -> Result<T> {
    crate::errors::raise("StopIteration", "")
}

fn first_item<'a>(p: &'a Project, pid: &str) -> Result<(i64, &'a PlaylistItem)> {
    match playlist_states(p)
        .into_iter()
        .find(|s| p.playlists[s.1].id == pid)
    {
        Some(s) => Ok((s.0, item_of(p, &s))),
        None => stop_iteration(),
    }
}

pub fn playlist_start(p: &Project, pid: &str, domain: &str) -> Result<String> {
    let (state, item) = first_item(p, pid)?;
    let flag = (if p.uses_playall()? {
        format!("{PLAYALL_REG} = 0; ")
    } else {
        String::new()
    }) + &no_override(p)?;
    Ok(flag + &item_start(state, item) + &item_jump(p, item, domain, 1)?)
}

pub fn playlist_dispatch(p: &Project, title: &Title) -> Result<String> {
    let mut cmds = Vec::new();
    for s in playlist_states(p) {
        let (state, pl, i) = (s.0, &p.playlists[s.1], s.2);
        let it = &pl.items[i];
        if it.title_id != title.id {
            continue;
        }
        let go = if i + 1 < pl.items.len() {
            let nxt = &pl.items[i + 1];
            let mut go = item_start(state + 1, nxt);
            if title_of(p, &nxt.title_id, "titleset")?.titleset == title.titleset {
                go += &item_jump(p, nxt, "title", title.titleset)?;
            } else {
                go += &format!("{NAV_REG} = {PLAYLIST_ROUTE}; call vmgm menu entry title;");
            }
            go
        } else {
            format!("{STATE_REG} = 0; {ITEM_END_REG} = 0; ") + &end_cmd(p, &pl.end_action, title.titleset)?
        };
        cmds.push(format!("if ({STATE_REG} == {state}) {{ {go} }}"));
    }
    Ok(cmds.join(" "))
}

/// Chapters of `title` at which some playlist item stops early (sorted, once each).
pub fn item_end_chapters(p: &Project, title_id: &str) -> Vec<i64> {
    let mut out: Vec<i64> = Vec::new();
    for s in playlist_states(p) {
        let it = item_of(p, &s);
        if it.title_id == title_id {
            if let Some(l) = it.last.filter(|l| *l != 0) {
                if !out.contains(&l) {
                    out.push(l);
                }
            }
        }
    }
    out.sort();
    out
}

fn menu_number(p: &Project, mid: &str) -> Result<i64> {
    Ok(menu_of(p, mid)?.number)
}

/// `title K` within the current titleset, else `titleset N title K`.
pub fn title_ref(p: &Project, tid: &str, from_ts: i64) -> Result<String> {
    let t = title_of(p, tid, "titleset")?;
    if t.titleset == from_ts {
        return Ok(format!("title {}", t.number));
    }
    Ok(format!("titleset {} title {}", t.titleset, t.number))
}

fn target(a: &Action) -> String {
    a.target.clone().unwrap_or_default()
}

/// What a None target does where Python looks it up (title(None) is None).
fn tref(p: &Project, a: &Action, ts: i64) -> Result<String> {
    match &a.target {
        Some(t) => title_ref(p, t, ts),
        None => none_attr("titleset"),
    }
}

pub fn button_command(
    p: &Project,
    act: &str,
    menu: Option<&Menu>,
    override_: Option<&str>,
) -> Result<String> {
    let reg = menu.and_then(button_reg);
    let cmd = if let Some(o) = override_.filter(|o| !o.is_empty()) {
        let a = action(act)?;
        let chap = if a.kind == "chapter" {
            format!(" chapter {}", a.num.to_str())
        } else {
            String::new()
        };
        let k = match p.overrides().iter().position(|x| x == o) {
            Some(k) => k + 1,
            None => return not_in_list(&Json::str(o)),
        };
        let oreg = r(&override_reg(p)?);
        let single = single(p)?.replace(&format!("{oreg} = 0; "), "");
        format!("{single}{oreg} = {k}; jump {}{chap};", tref(p, &a, 1)?)
    } else {
        menu_domain_command(p, act)?
    };
    let leaves = !["audio", "subtitle", "angle"].contains(&action(act)?.kind.as_str());
    Ok(match reg {
        Some(reg) if leaves => format!("{reg} = button; {cmd}"),
        _ => cmd,
    })
}

pub fn menu_domain_command(p: &Project, act: &str) -> Result<String> {
    let a = action(act)?;
    let single = single(p)?;
    Ok(match a.kind.as_str() {
        "commands" => return script(p, &target(&a), &|x| menu_domain_command(p, x)),
        "menu" => {
            let t = target(&a);
            format!("{}jump menu {};", entry(p, &t, &a.num)?, menu_number(p, &t)?)
        }
        "playlist" => playlist_start(p, &target(&a), "menu")?,
        "playall" => {
            let mut reset = if p.uses_playlists() {
                format!("{STATE_REG} = 0; {ITEM_END_REG} = 0; ")
            } else {
                String::new()
            };
            reset += &no_override(p)?;
            format!(
                "{reset}{PLAYALL_REG} = 1; jump {};",
                title_ref(p, &first_title(p)?.id, 1)?
            )
        }
        "resume" => {
            let first = format!("{single}jump {};", title_ref(p, &first_title(p)?.id, 1)?);
            format!("if ({} == 1) {{ resume; }} {first}", r(&resume_reg(p)?))
        }
        "title" => format!("{single}jump {};", tref(p, &a, 1)?),
        "chapter" => format!("{single}jump {} chapter {};", tref(p, &a, 1)?, a.num.to_str()),
        "audio" => format!("audio = {};", add(&a.num, -1)?.to_str()),
        "subtitle" => subtitle_set(&a.num)?,
        // (SPRM3, from 1: vtskit.lang's SetSTN)
        "angle" => format!("angle = {};", a.num.to_str()),
        _ => "exit;".into(),
    })
}

fn subtitle_set(num: &Json) -> Result<String> {
    if crate::json::py_eq(num, &Json::Int(0)) {
        return Ok("subtitle = 0;".into());
    }
    Ok(format!("subtitle = {};", add(&add_left(64, num)?, -1)?.to_str()))
}

/// `k + a` (the int on the left, for the error's words).
fn add_left(k: i64, a: &Json) -> Result<Json> {
    match a {
        Json::Int(_) | Json::Bool(_) | Json::Float(_) | Json::Big(_) => add(a, k),
        other => crate::errors::raise(
            "TypeError",
            format!("unsupported operand type(s) for +: 'int' and '{}'", other.class()),
        ),
    }
}

fn streams(audio: &Json, subtitle: &Json) -> Result<String> {
    let mut out = if audio.truthy() {
        format!("audio = {}; ", add(audio, -1)?.to_str())
    } else {
        String::new()
    };
    if !matches!(subtitle, Json::Null) {
        out += &(subtitle_set(subtitle)? + " ");
    }
    Ok(out)
}

pub fn stream_prefix(b: &Button) -> Result<String> {
    streams(&b.audio, &b.subtitle)
}

/// [(transition key, menu PGC number)] of the link transitions.
pub fn transition_pgcs(p: &Project) -> Vec<(Json, i64)> {
    if p.menus.is_empty() {
        return vec![];
    }
    let first = p.menus.iter().map(|m| m.loop_pgc).max().unwrap() + 1;
    p.link_transitions()
        .into_iter()
        .enumerate()
        .map(|(k, key)| (key, first + k as i64))
        .collect()
}

fn transition_key(b: &Button) -> Json {
    Json::Arr(vec![
        crate::model::os(&b.transition),
        Json::str(&b.action),
        crate::model::os(&b.override_),
        b.audio.clone(),
        b.subtitle.clone(),
    ])
}

pub fn menu_button_command(p: &Project, menu: &Menu, b: &Button) -> Result<String> {
    if b.transition.as_deref().is_some_and(|t| !t.is_empty()) {
        let reg = button_reg(menu);
        let key = transition_key(b);
        let n = match transition_pgcs(p)
            .into_iter()
            .find(|(k, _)| crate::json::py_eq(k, &key))
        {
            Some((_, n)) => n,
            None => return crate::errors::key_error(&key),
        };
        let go = format!("jump menu {n};");
        return Ok(match reg {
            Some(reg) => format!("{reg} = button; {go}"),
            None => go,
        });
    }
    Ok(stream_prefix(b)? + &button_command(p, &b.action, Some(menu), b.override_.as_deref())?)
}

pub fn transition_post(p: &Project, key: &Json) -> Result<String> {
    let k = key.as_arr().unwrap();
    let action = k[1].as_str().unwrap_or("");
    let ov = k[2].as_str();
    Ok(streams(&k[3], &k[4])? + &button_command(p, action, None, ov)?)
}

pub fn default_subtitle(p: &Project) -> Option<usize> {
    for t in &p.titles {
        for (j, s) in t.subtitles.iter().enumerate() {
            if s.default {
                return Some(j);
            }
        }
    }
    None
}

pub fn forced_subtitle(p: &Project) -> Option<usize> {
    for t in &p.titles {
        for (j, s) in t.subtitles.iter().enumerate() {
            if s.forced {
                return Some(j);
            }
        }
    }
    None
}

pub fn default_audio(p: &Project) -> Option<usize> {
    for t in &p.titles {
        for (j, a) in t.audio_tracks.iter().enumerate() {
            if a.default {
                return Some(j);
            }
        }
    }
    None
}

pub fn start_streams(p: &Project) -> String {
    let (sub, aud) = (default_subtitle(p), default_audio(p));
    let mut pre = match aud {
        Some(a) => format!("audio = {a}; "),
        None => String::new(),
    };
    if let Some(s) = sub {
        pre += &format!("subtitle = {}; ", 64 + s);
    } else if let Some(f) = forced_subtitle(p) {
        pre += &format!("subtitle = {f}; ");
    } else if p.disc.subtitles_off {
        pre += "subtitle = 0; ";
    }
    pre
}

/// <post> of `title` (None: one in titleset 1).
pub fn end_command(p: &Project, act: &str, title: Option<&Title>) -> Result<String> {
    let lists = match title {
        Some(t) => playlist_dispatch(p, t)?,
        None => String::new(),
    };
    let rest = post_rest(p, act, title)?;
    let mut rest = if lists.is_empty() {
        rest
    } else {
        format!("{lists} {rest}")
    };
    if let Some(t) = title {
        let ovs = p.overrides();
        if !ovs.is_empty() {
            let o = r(&override_reg(p)?);
            let mut parts = Vec::new();
            for (k, a) in ovs.iter().enumerate() {
                parts.push(format!(
                    "if ({o} == {}) {{ {o} = 0; {} }}",
                    k + 1,
                    end_cmd(p, a, t.titleset)?
                ));
            }
            rest = parts.join(" ") + " " + &rest;
        }
        if p.uses_resume() {
            rest = format!("{} = 0; {rest}", r(&resume_reg(p)?));
        }
    }
    Ok(rest)
}

pub fn playall_next<'a>(p: &'a Project, title: &Title) -> Option<&'a Title> {
    // (titles.index(title): the first equal one; ids are unique once built)
    let i = p.titles.iter().position(|t| t.id == title.id)?;
    p.titles.get(i + 1)
}

fn post_rest(p: &Project, act: &str, title: Option<&Title>) -> Result<String> {
    let ts = title.map(|t| t.titleset).unwrap_or(1);
    if let Some(t) = title {
        if p.uses_playall()? {
            let pre = match playall_next(p, t) {
                None => format!("{PLAYALL_REG} = 0; "),
                Some(n) => format!(
                    "if ({PLAYALL_REG} == 1) {{ jump {}; }} ",
                    title_ref(p, &n.id, ts)?
                ),
            };
            return Ok(pre + &end_cmd(p, act, ts)?);
        }
    }
    end_cmd(p, act, ts)
}

/// author._end_command(project, action, ts).
pub fn end_cmd(p: &Project, act: &str, ts: i64) -> Result<String> {
    let a = action(act)?;
    Ok(match a.kind.as_str() {
        "commands" => return script(p, &target(&a), &|x| end_cmd(p, x, ts)),
        "audio" => format!("audio = {};", add(&a.num, -1)?.to_str()),
        "subtitle" => subtitle_set(&a.num)?,
        "angle" => format!("angle = {};", a.num.to_str()),
        "menu" => {
            let t = target(&a);
            let reg = format!("{}{NAV_REG} = {};", entry(p, &t, &a.num)?, menu_number(p, &t)?);
            if ts == 1 {
                format!("{reg} call menu entry root;")
            } else {
                format!("{reg} call vmgm menu entry title;")
            }
        }
        "title" => format!("jump {};", tref(p, &a, ts)?),
        "chapter" => {
            let tid = target(&a);
            let t = p.title(&tid);
            if crate::json::py_eq(&a.num, &Json::Int(1)) {
                return Ok(format!("jump {};", title_ref(p, &tid, ts)?));
            }
            let t = match t {
                Some(t) => t,
                None => return none_attr("titleset"),
            };
            if t.titleset == ts {
                return Ok(format!("jump title {} chapter {};", t.number, a.num.to_str()));
            }
            let ends = end_chapters(p)?;
            let k = match ends
                .iter()
                .position(|(x, n)| *x == tid && crate::json::py_eq(n, &a.num))
            {
                Some(k) => k as i64,
                None => {
                    return value_error(format!(
                        "({}, {}) is not in list",
                        crate::py::repr_str(&tid),
                        a.num.repr()
                    ))
                }
            };
            format!("{NAV_REG} = {}; call vmgm menu entry title;", CHAPTER_ROUTE + k)
        }
        "playlist" => {
            let (state, item) = first_item(p, &target(&a))?;
            let flag = (if p.uses_playall()? {
                format!("{PLAYALL_REG} = 0; ")
            } else {
                String::new()
            }) + &no_override(p)?;
            let go = flag + &item_start(state, item);
            if title_of(p, &item.title_id, "titleset")?.titleset == ts {
                return Ok(go + &item_jump(p, item, "title", ts)?);
            }
            go + &format!("{NAV_REG} = {PLAYLIST_ROUTE}; call vmgm menu entry title;")
        }
        "playall" => format!(
            "{PLAYALL_REG} = 1; jump {};",
            title_ref(p, &first_title(p)?.id, ts)?
        ),
        "lastmenu" => {
            let reg = format!("{NAV_REG} = {};", r(&last_menu_reg(p)?));
            if ts == 1 {
                return Ok(format!("{reg} call menu entry root;"));
            }
            let none = if p.uses_remote_menu() {
                format!("if ({NAV_REG} == 0) {{ {NAV_REG} = {MENUKEY_REG}; }} ")
            } else {
                String::new()
            };
            format!("{reg} {none}if ({NAV_REG} == 0) {{ {NAV_REG} = 1; }} call vmgm menu entry title;")
        }
        _ => "exit;".into(),
    })
}

pub fn title_button_command(p: &Project, title: &Title, act: &str) -> Result<String> {
    let a = action(act)?;
    match a.kind.as_str() {
        "commands" => return script(p, &target(&a), &|x| title_button_command(p, title, x)),
        "audio" => return Ok(format!("audio = {};", add(&a.num, -1)?.to_str())),
        "subtitle" => return subtitle_set(&a.num),
        "angle" => return Ok(format!("angle = {};", a.num.to_str())),
        _ => {}
    }
    let end = end_cmd(p, act, title.titleset)?;
    Ok(match a.kind.as_str() {
        "title" | "chapter" => single(p)? + &end,
        "playall" => {
            let reset = if p.uses_playlists() {
                format!("{STATE_REG} = 0; {ITEM_END_REG} = 0; ")
            } else {
                String::new()
            };
            reset + &no_override(p)? + &end
        }
        _ => end,
    })
}

fn first_play_action(p: &Project) -> Result<Action> {
    match &p.disc.first_play {
        Some(f) => action(f),
        None => none_attr("partition"),
    }
}

pub fn first_play_command(p: &Project) -> Result<String> {
    let a = first_play_action(p)?;
    let mut pre = start_streams(p);
    let mut tgt = a.target.clone();
    match a.kind.as_str() {
        "menu" => {
            let t = target(&a);
            let n = menu_number(p, &t)?;
            return Ok(format!(
                "{pre}{}{NAV_REG} = {n}; jump titleset 1 menu entry root;",
                entry(p, &t, &a.num)?
            ));
        }
        "playlist" => return Ok(pre + &playlist_start(p, &target(&a), "vmgm")?),
        "playall" => {
            pre += &format!("{PLAYALL_REG} = 1; ");
            tgt = Some(first_title(p)?.id.clone());
        }
        _ => {}
    }
    let t = match tgt.as_deref().and_then(|x| p.title(x)) {
        Some(t) => t,
        None => return none_attr("titleset"),
    };
    if t.titleset == 1 {
        return Ok(format!("{pre}jump title {};", t.number));
    }
    Ok(format!("{pre}jump titleset {} title {};", t.titleset, t.number))
}

/// How many subpicture streams have the shapes of the buttons over a title: one for each subtitle a title of the disc
/// has, so that a player lights the buttons whichever is chosen, and nothing has to be chosen for them (§566).
pub fn button_streams(p: &Project) -> usize {
    if crate::contract::as_1_6() {
        return 1;
    }
    p.subtitle_langs().len().max(1)
}

pub fn title_pre(p: &Project, title: &Title) -> Result<Option<String>> {
    let mut cmds = Vec::new();
    if p.uses_remote_menu() {
        let n = match title.remote_menu.as_deref().filter(|m| !m.is_empty()) {
            Some(m) => menu_number(p, m)?,
            None => 1,
        };
        cmds.push(format!("{MENUKEY_REG} = {n};"));
    }
    if p.uses_resume() {
        cmds.push(format!("{} = 1;", r(&resume_reg(p)?)));
    }
    let n = p.subtitle_langs().len();
    if !title.buttons.is_empty() && n > 0 {
        cmds.push(if crate::contract::as_1_6() {
            "subtitle = 0;".into()
        } else {
            // (the subtitles chosen stay chosen: their stream has the buttons' shapes. A player that is on none of the
            // disc's streams goes to the first, not shown)
            format!("if (subtitle >= {n}) {{ if (subtitle < 64) {{ subtitle = 0; }} }} if (subtitle >= {}) {{ subtitle = 0; }}", 64 + n)
        });
    }
    let s = cmds.join(" ");
    Ok(if s.is_empty() { None } else { Some(s) })
}

fn titleset_count(p: &Project, py311: bool) -> Result<i64> {
    match p.titleset_count() {
        Some(n) => Ok(n),
        None => value_error(if py311 {
            "max() arg is an empty sequence"
        } else {
            "max() iterable argument is empty"
        }),
    }
}

pub fn vmgm_title_command(p: &Project, py311: bool) -> Result<String> {
    let mut cmds = Vec::new();
    if p.uses_playlists() {
        let mut go = Vec::new();
        for s in playlist_states(p) {
            go.push(format!(
                "if ({STATE_REG} == {}) {{ {} }}",
                s.0,
                item_jump(p, item_of(p, &s), "vmgm", 1)?
            ));
        }
        cmds.push(format!(
            "if ({NAV_REG} == {PLAYLIST_ROUTE}) {{ {NAV_REG} = 0; {} }}",
            go.join(" ")
        ));
    }
    let ends = if titleset_count(p, py311)? > 1 {
        end_chapters(p)?
    } else {
        vec![]
    };
    for (k, (tid, n)) in ends.iter().enumerate() {
        let t = title_of(p, tid, "titleset")?;
        cmds.push(format!(
            "if ({NAV_REG} == {}) {{ {NAV_REG} = 0; jump titleset {} title {} chapter {}; }}",
            CHAPTER_ROUTE + k as i64,
            t.titleset,
            t.number,
            n.to_str()
        ));
    }
    if p.uses_remote_menu() {
        cmds.push(format!("{MENUKEY_REG} = 0;"));
    }
    if let Some(tk) = p.disc.title_key.as_deref().filter(|t| !t.is_empty()) {
        let a = action(tk)?;
        if a.kind == "playlist" {
            cmds.push(format!(
                "if ({NAV_REG} == 0) {{ {} }}",
                playlist_start(p, &target(&a), "vmgm")?
            ));
        } else if a.kind == "menu" {
            let t = target(&a);
            if menu_number(p, &t)? != 1 || a.num.truthy() {
                cmds.push(format!(
                    "if ({NAV_REG} == 0) {{ {}{NAV_REG} = {}; }}",
                    entry(p, &t, &a.num)?,
                    menu_number(p, &t)?
                ));
            }
        } else if a.kind == "title" || a.kind == "playall" {
            let t = if a.kind == "playall" {
                first_title(p)?
            } else {
                match a.target.as_deref().and_then(|x| p.title(x)) {
                    Some(t) => t,
                    None => return none_attr("global_number"),
                }
            };
            let mut flag = if p.uses_playall()? {
                format!("{PLAYALL_REG} = {}; ", if a.kind == "playall" { 1 } else { 0 })
            } else {
                String::new()
            };
            if p.uses_playlists() {
                flag = format!("{STATE_REG} = 0; {ITEM_END_REG} = 0; ") + &flag;
            }
            flag += &no_override(p)?;
            cmds.push(format!(
                "if ({NAV_REG} == 0) {{ {flag}jump title {}; }}",
                t.global_number
            ));
        }
    }
    cmds.push("jump titleset 1 menu entry root;".into());
    Ok(cmds.join(" "))
}

pub fn menu_pre(p: &Project, m: &Menu) -> Result<String> {
    let mut cmds = menu_pre_list(p, m)?;
    if p.uses_last_menu()? && first_button_on_entry(p, m)? && !m.buttons.is_empty() {
        cmds.push("button = 1024;".into());
    }
    Ok(cmds.join(" "))
}

/// Whether entering `menu` always highlights button 1.
pub fn first_button_on_entry(p: &Project, m: &Menu) -> Result<bool> {
    if m.buttons_at_loop {
        return Ok(button_pre(p, m, true)?.is_empty());
    }
    let prefix = format!("{} = ", r(&last_menu_reg(p)?));
    Ok(!menu_pre_list(p, m)?.iter().any(|c| !c.starts_with(&prefix)))
}

fn menu_pre_list(p: &Project, m: &Menu) -> Result<Vec<String>> {
    let mut cmds = Vec::new();
    if m.number == 1 {
        if p.uses_remote_menu() {
            cmds.push(format!(
                "if ({NAV_REG} == 0) {{ {NAV_REG} = {MENUKEY_REG}; }} {MENUKEY_REG} = 0;"
            ));
        }
        for o in &p.menus {
            if o.number != 1 {
                cmds.push(format!(
                    "if ({NAV_REG} == {n}) {{ {NAV_REG} = 0; jump menu {n}; }}",
                    n = o.number
                ));
            }
        }
        cmds.push(format!("{NAV_REG} = 0;"));
    }
    if p.uses_last_menu()? {
        cmds.push(format!("{} = {};", r(&last_menu_reg(p)?), m.number));
    }
    if !matches!(m.loop_, Json::Null) {
        cmds.push(format!("{LOOP_REG} = 0;"));
    }
    cmds.extend(button_pre(p, m, !m.buttons_at_loop)?);
    Ok(cmds)
}

/// The default button's place (1-based), or ValueError when it is not a button.
fn default_place(m: &Menu) -> Result<i64> {
    if !m.default_button.truthy() {
        return Ok(1);
    }
    match m
        .buttons
        .iter()
        .position(|b| Json::str(&b.id) == m.default_button)
    {
        Some(k) => Ok(k as i64 + 1),
        None => not_in_list(&m.default_button),
    }
}

pub fn button_pre(p: &Project, m: &Menu, clear: bool) -> Result<Vec<String>> {
    let default = default_place(m)?;
    let reg = button_reg(m);
    let mut cmds = if let Some(reg) = reg {
        vec![format!(
            "if ({reg} != 0) {{ button = {reg}; }} else {{ button = {}; }}",
            default * 1024
        )]
    } else if m.default_button.truthy() || m.remember_button.truthy() || !crate::contract::as_1_6() {
        // (always said: a player keeps the number of the button used in the menu before; §533)
        vec![format!("button = {};", default * 1024)]
    } else {
        vec![]
    };
    if p.entry_buttons()?.iter().any(|(k, _)| *k == m.id) {
        let e = r(&entry_reg(p)?);
        if cmds.is_empty() {
            cmds.push(format!("button = {};", default * 1024));
        }
        cmds.push(format!("if ({e} != 0) {{ button = {e}; }}"));
        if clear {
            cmds.push(format!("{e} = 0;"));
        }
    }
    Ok(cmds)
}

/// Commands after a title or a menu that may run to their end (a script's if and else): the player stops there, and does
/// not run into the buttons' commands, which lie behind them (§533)
pub(crate) fn ended(post: String) -> String {
    let text = post.trim_end();
    let last = text.strip_suffix(';').unwrap_or(text).rsplit([';', '}']).next().unwrap_or("").trim_start();
    if !crate::contract::as_1_6() && (text.ends_with('}') || last.starts_with("else") || last.starts_with("if")) {
        return format!("{text} exit;");
    }
    post
}

pub fn menu_post(p: &Project, m: &Menu) -> Result<String> {
    let cell = if m.loop_point != 0.0 && !m.buttons_at_loop {
        2
    } else {
        1
    };
    if matches!(m.loop_, Json::Null) {
        return Ok(format!("jump cell {cell};"));
    }
    Ok(format!(
        "{LOOP_REG} += 1; if ({LOOP_REG} lt {}) {{ jump cell {cell}; }} ",
        m.loop_.to_str()
    ) + &menu_domain_command(p, &m.end_action)?)
}

/// xml.sax.saxutils.quoteattr.
pub fn quoteattr(data: &str) -> String {
    let d = data
        .replace('&', "&amp;")
        .replace('>', "&gt;")
        .replace('<', "&lt;")
        .replace('\n', "&#10;")
        .replace('\r', "&#13;")
        .replace('\t', "&#9;");
    if d.contains('"') {
        if d.contains('\'') {
            format!("\"{}\"", d.replace('"', "&quot;"))
        } else {
            format!("'{d}'")
        }
    } else {
        format!("\"{d}\"")
    }
}

fn ft(x: f64) -> Result<String> {
    crate::project::format_time(&Json::Float(x))
}

pub fn menu_vob(m: &Menu, path: &str) -> Result<String> {
    if m.loop_point == 0.0 || m.buttons_at_loop {
        return Ok(format!("<vob file={}/>", quoteattr(path)));
    }
    let lp = ft(m.loop_point)?;
    Ok(format!(
        "<vob file={}><cell start=\"0\" end=\"{lp}\" chapter=\"1\"/><cell start=\"{lp}\"/></vob>",
        quoteattr(path)
    ))
}

fn fps_json(p: &Project) -> Vec<Json> {
    let f = p.disc.fps();
    vec![Json::Int(f.0), Json::Int(f.1)]
}

fn chapters_json(t: &Title) -> Vec<Json> {
    t.chapters.iter().map(|c| Json::Float(*c)).collect()
}

pub fn chapters_attr(t: &Title, fps: &[Json]) -> Result<String> {
    let (_, marks) = crate::project::chapter_points(&chapters_json(t), fps)?;
    let parts: Result<Vec<String>> = marks.into_iter().map(ft).collect();
    Ok(parts?.join(","))
}

pub fn title_vob(p: &Project, t: &Title, path: &str) -> Result<String> {
    let ends = item_end_chapters(p, &t.id);
    let fps = fps_json(p);
    let points = crate::project::chapter_points(&chapters_json(t), &fps)?.1;
    let held = t
        .slideshow
        .as_ref()
        .is_some_and(|s| s.advance == Json::str("manual"));
    if ends.is_empty() && !held {
        return Ok(format!(
            "<vob file={} chapters=\"{}\"/>",
            quoteattr(path),
            chapters_attr(t, &fps)?
        ));
    }
    let pause = if held { " pause=\"inf\"" } else { "" };
    let mut cells = String::new();
    for (k0, start) in points.iter().enumerate() {
        let k = k0 + 1;
        let end = if k < points.len() {
            format!(" end=\"{}\"", ft(points[k])?)
        } else {
            String::new()
        };
        let cmd = if ends.contains(&(k as i64)) {
            format!("if ({ITEM_END_REG} == {k}) jump pgc tail;")
        } else {
            String::new()
        };
        cells += &format!(
            "<cell start=\"{}\"{end} chapter=\"1\"{pause}>{cmd}</cell>",
            ft(*start)?
        );
    }
    Ok(format!("<vob file={}>{cells}</vob>", quoteattr(path)))
}

pub fn video_tag(standard: &str, aspect: &str, caption: bool) -> String {
    let ws = if aspect == "16:9" {
        " widescreen=\"nopanscan\""
    } else {
        ""
    };
    let cc = if caption { " caption=\"field1\"" } else { "" };
    format!(
        "<video format=\"{}\" aspect=\"{aspect}\"{ws}{cc}/>",
        standard.to_lowercase()
    )
}

pub fn audio_tags(p: &Project, titles: &[&Title]) -> Vec<String> {
    let codec = &titles[0].audio_codec;
    let base = if *codec == Json::str("lpcm") {
        "format=\"pcm\" quant=\"16bps\" samplerate=\"48khz\" channels=\"2\"".to_string()
    } else {
        format!(
            "format=\"{}\" channels=\"{}\"",
            codec.to_str(),
            titles[0].audio_channels.to_str()
        )
    };
    let n = titles.iter().map(|t| t.audio_tracks.len()).max().unwrap_or(0);
    let n = if n == 0 { 1 } else { n };
    let mut langs = p.audio_langs();
    langs.resize(langs.len().max(n), Json::Null);
    langs.truncate(n);
    langs
        .iter()
        .map(|l| {
            let lang = if l.truthy() {
                format!(" lang=\"{}\"", l.to_str())
            } else {
                String::new()
            };
            format!("<audio {base}{lang}/>")
        })
        .collect()
}

pub fn subpicture_tags(p: &Project, titles: &[&Title]) -> Vec<String> {
    let n = titles.iter().map(|t| t.subtitles.len()).max().unwrap_or(0);
    p.subtitle_langs()
        .iter()
        .take(n)
        .map(|l| {
            if l.truthy() {
                format!("<subpicture lang=\"{}\"/>", l.to_str())
            } else {
                "<subpicture/>".into()
            }
        })
        .collect()
}

/// Where the build's files are, for build_xml (as the parity cases name them).
pub trait Files {
    /// the menu's .mpg, or its intro and loop for a menu whose buttons wait for the loop
    fn menu(&self, m: &Menu) -> Result<(String, Option<String>)>;
    fn title(&self, t: &Title) -> Result<String>;
    fn transition(&self, video: &Json) -> Result<String>;
}

pub fn build_xml(p: &Project, files: &dyn Files, dest: &str, py311: bool) -> Result<String> {
    let disc = &p.disc;
    let count = titleset_count(p, py311)?;
    let multi = count > 1;
    let jumppad = if multi { " jumppad=\"yes\"" } else { "" };
    let mut x = vec![
        format!("<dvdauthor dest={}{jumppad}>", quoteattr(dest)),
        "  <vmgm>".into(),
        format!("    <fpc>{}</fpc>", first_play_command(p)?),
    ];
    let vt = |aspect: &str, cc: bool| video_tag(&disc.standard, aspect, cc);
    if !p.menus.is_empty() {
        x.push("    <menus>".into());
        x.push(format!("      {}", vt(&disc.aspect, false)));
        x.push(format!(
            "      <pgc entry=\"title\"><pre>{}</pre></pgc>",
            vmgm_title_command(p, py311)?
        ));
        x.push("    </menus>".into());
    }
    x.push("  </vmgm>".into());
    x.push("  <titleset>".into());
    if !p.menus.is_empty() {
        x.push("    <menus>".into());
        x.push(format!("      {}", vt(&disc.aspect, false)));
        for m in &p.menus {
            let attrs = if m.number == 1 { " entry=\"root\"" } else { "" };
            x.push(format!("      <pgc{attrs}>"));
            let pre = menu_pre(p, m)?;
            if !pre.is_empty() {
                x.push(format!("        <pre>{pre}</pre>"));
            }
            let (first, loop_) = files.menu(m)?;
            if m.buttons_at_loop {
                x.push(format!("        <vob file={}/>", quoteattr(&first)));
                x.push(format!("        <post>jump menu {};</post>", m.loop_pgc));
                x.push("      </pgc>".into());
                x.push("      <pgc>".into());
                let again = button_pre(p, m, true)?;
                if !again.is_empty() {
                    x.push(format!("        <pre>{}</pre>", again.join(" ")));
                }
            }
            for b in &m.buttons {
                x.push(format!(
                    "        <button name={}>{}</button>",
                    quoteattr(&b.id),
                    menu_button_command(p, m, b)?
                ));
            }
            let vob = if m.buttons_at_loop {
                loop_.unwrap_or_default()
            } else {
                first
            };
            x.push(format!("        {}", menu_vob(m, &vob)?));
            x.push(format!("        <post>{}</post>", ended(menu_post(p, m)?)));
            x.push("      </pgc>".into());
        }
        for (key, _) in transition_pgcs(p) {
            let k = key.as_arr().unwrap();
            x.push("      <pgc>".into());
            x.push(format!(
                "        <vob file={}/>",
                quoteattr(&files.transition(&k[0])?)
            ));
            x.push(format!("        <post>{}</post>", ended(transition_post(p, &key)?)));
            x.push("      </pgc>".into());
        }
        x.push("    </menus>".into());
    }
    for ts in 1..=count {
        if ts > 1 {
            x.push("  <titleset>".into());
        }
        let titles = p.titleset_titles(ts);
        let t0 = match titles.first() {
            Some(t) => *t,
            None => return crate::errors::raise("IndexError", "list index out of range"),
        };
        let aspect0 = t0.aspect.clone().unwrap_or_else(|| "None".into());
        if ts > 1 && !p.menus.is_empty() {
            let target = if p.uses_remote_menu() {
                format!("{NAV_REG} = {MENUKEY_REG}; if ({NAV_REG} == 0) {{ {NAV_REG} = 1; }}")
            } else {
                format!("{NAV_REG} = 1;")
            };
            x.push("    <menus>".into());
            x.push(format!("      {}", vt(&aspect0, false)));
            x.push(format!(
                "      <pgc entry=\"root\"><pre>{target} jump vmgm menu entry title;</pre></pgc>"
            ));
            x.push("    </menus>".into());
        }
        x.push("    <titles>".into());
        let cc = titles
            .iter()
            .any(|t| t.captions.as_deref().is_some_and(|c| !c.is_empty()));
        x.push(format!("      {}", vt(&aspect0, cc)));
        for tag in audio_tags(p, &titles)
            .into_iter()
            .chain(subpicture_tags(p, &titles))
        {
            x.push(format!("      {tag}"));
        }
        for t in &titles {
            x.push("      <pgc>".into());
            if let Some(pre) = title_pre(p, t)? {
                x.push(format!("        <pre>{pre}</pre>"));
            }
            x.push(format!("        {}", title_vob(p, t, &files.title(t)?)?));
            for b in &t.buttons {
                let name = match &b.id {
                    Json::Str(s) => s.clone(),
                    other => {
                        return crate::errors::raise(
                            "AttributeError",
                            format!("'{}' object has no attribute 'replace'", other.class()),
                        )
                    }
                };
                x.push(format!(
                    "        <button name={}>{}</button>",
                    quoteattr(&name),
                    title_button_command(p, t, &b.action)?
                ));
            }
            x.push(format!(
                "        <post>{}</post>",
                ended(end_command(p, &t.end_action, Some(t))?)
            ));
            x.push("      </pgc>".into());
        }
        x.push("    </titles>".into());
        x.push("  </titleset>".into());
    }
    x.push("</dvdauthor>".into());
    x.push(String::new());
    Ok(x.join("\n"))
}
