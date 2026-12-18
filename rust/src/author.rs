//! The parts of oncemore.author that the project's checks use: which of a
//! DVD's player registers the navigation takes, and which it leaves to the
//! resume flag, the end-action override, the last menu, a link's button
//! and the scripts' variables; and the chapters end actions go to.

use crate::errors::{value_error, Result};
use crate::json::Json;
use crate::model::{action, Menu, Project};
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
