//! The flowchart's links made at once (DECISIONS §569): the plan, a picture of the menus as they would be, and the
//! project with the steps that were kept, which the page puts in its place as one change.

use std::collections::HashSet;

use super::api::{get, obj, project_or_saved};
use super::media::{asked, stoppable};
use super::{App, Ctx, Res};
use crate::autolink::{self, How, Spot, Step, MOST};
use crate::designs::{self, Fonts};
use crate::json::{self, Json};
use crate::model::{Menu, Project};
use crate::{pyos, tools};

pub fn dispatch(ctx: &mut Ctx, key: &str) -> Option<Res<()>> {
    Some(match key {
        "post_autolink" => answer(ctx),
        _ => return None,
    })
}

/// {project, words: {lang}}: the steps. With `on` (the ids of those that are kept) and `look` or `write` also what
/// they make: a picture of one menu (`look`: its id, or "" for the first that changes), or the whole project.
fn answer(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let data = project_or_saved(app, &body)?;
    let lang = get(&body, "words").get("lang").and_then(Json::as_str).unwrap_or("").to_string();
    let found = stoppable(app, &body, || {
        let p = app.build(&data, false, false, None)?;
        let plan = autolink::plan(&data, &p, lang == "ja", &undrawn(app, &data, &p)?)?;
        let mut out = vec![
            ("steps", Json::Arr(plan.steps.iter().map(Step::to_json).collect())),
            ("left", Json::Arr(plan.left.iter().map(autolink::Left::to_json).collect())),
            ("home", plan.home.as_deref().map_or(Json::Null, Json::str)),
        ];
        let (write, look) = (get(&body, "write").truthy(), get(&body, "look"));
        if !write && look == Json::Null {
            return Ok(obj(out));
        }
        let on: Option<HashSet<String>> = get(&body, "on").as_arr().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect());
        let steps: Vec<Step> = plan.steps.iter().filter(|s| on.as_ref().map_or(s.on, |o| o.contains(&s.id))).cloned().collect();
        let mut made = make(app, &data, &steps, &lang, write)?;
        made.menus.sort_by_key(|m| plan.home.as_deref() != Some(m.split('~').next().unwrap_or("")));
        out.push(("changed", Json::Arr(made.menus.iter().map(|m| Json::str(m)).collect())));
        out.push(("no_room", Json::Arr(made.no_room.iter().map(|m| Json::str(m)).collect())));
        if write {
            out.push(("project", made.project));
            return Ok(obj(out));
        }
        let want = look.as_str().unwrap_or("").to_string();
        if let Some(menu) = made.menus.iter().find(|m| **m == want).or(made.menus.first()) {
            // (a menu that cannot be drawn does not keep its links from being made: the page says why)
            let seen = match app.render_preview(&made.project, &Json::str(menu), &asked(&body)) {
                Ok(Json::Obj(mut r)) => {
                    r.push(("menu".into(), Json::str(menu)));
                    let mine = made.new.iter().filter(|(m, _, _)| m == menu);
                    r.push(("new".into(), Json::Arr(mine.map(|(_, b, step)| obj(vec![("id", Json::str(b)), ("step", Json::str(step))])).collect())));
                    Json::Obj(r)
                }
                Ok(_) => Json::Null,
                Err(e) if e.kind == "Cancelled" => return Err(e.into()),
                Err(e) => obj(vec![("menu", Json::str(menu)), ("error", designs::told(&e))]),
            };
            out.push(("look", seen));
        }
        Ok(obj(out))
    })?;
    ctx.json(&found);
    Ok(())
}

#[derive(Clone)]
struct Made {
    project: Json,
    /// the menus (and pages of menus) with something new to look at, in the order they are to be seen
    menus: Vec<String>,
    /// (menu, button, step): those that are new, have other words, or lead somewhere now
    new: Vec<(String, String, String)>,
    /// the steps whose button found no place
    no_room: Vec<String>,
}

fn page_id(menu: &str, page: i64) -> String {
    if page > 1 {
        format!("{menu}~{page}")
    } else {
        menu.to_string()
    }
}

fn number(v: Option<&Json>) -> i64 {
    match v {
        Some(Json::Int(n)) => *n,
        _ => 0,
    }
}

/// What is no letter in the names of what can be opened, and the menus' font does not have: an emoji, a sign,
/// something nobody sees. (A letter it does not have is said, as on a button made by hand.)
fn undrawn(app: &App, data: &Json, p: &Project) -> Res<HashSet<char>> {
    let all = ["titles", "playlists"].into_iter().filter_map(|k| data.get(k).and_then(Json::as_arr)).flatten();
    let sign = |c: &char| !c.is_alphanumeric() && !c.is_ascii_graphic() && !c.is_whitespace();
    let signs: String = all.filter_map(|x| x.get("name").and_then(Json::as_str)).flat_map(|n| crate::unicode::whole(n).chars().filter(sign).collect::<Vec<_>>()).collect();
    if signs.is_empty() {
        return Ok(HashSet::new());
    }
    let work = pyos::mkdtemp("oncemore-links-")?;
    let r = app.cx().builder(p, &work, false, |mb| Ok(mb.undrawn(&signs)));
    pyos::rmtree(&work);
    Ok(r?.into_iter().collect())
}

/// A button is written in the font of the one it is like, or its own. Where that has not all its letters (a Latin font,
/// a name in kanji), it takes the font of the disc.
fn letters(app: &App, data: &mut Json, menu: &str, ids: &[String]) -> Res<()> {
    let all = data.get("menus").and_then(Json::as_arr).into_iter().flatten().find(|m| m.get("id").and_then(Json::as_str) == Some(menu));
    let own = |b: &Json| b.get("font").is_some_and(Json::truthy) && b.get("id").and_then(Json::as_str).is_some_and(|id| ids.iter().any(|x| x == id));
    if !all.and_then(|m| m.get("buttons")).and_then(Json::as_arr).into_iter().flatten().any(own) {
        return Ok(());
    }
    let p = app.build(data, false, true, None)?;
    for b in p.menus.iter().filter(|m| m.id.split('~').next() == Some(menu)).flat_map(|m| &m.buttons).filter(|b| ids.contains(&b.id)) {
        let lacks = |f: &String| crate::fontcheck::missing(f, &b.label.to_str()).is_ok_and(|l| !l.is_empty());
        if b.style.font.as_ref().is_some_and(lacks) {
            if let Some(b) = autolink::button_mut(data, menu, &b.id) {
                b.retain(|(k, _)| k != "font");
            }
        }
    }
    Ok(())
}

/// The project with the steps in it. `write`: the pictures a design needs are written into the project as well.
fn make(app: &App, data: &Json, steps: &[Step], lang: &str, write: bool) -> Res<Made> {
    let mut made = Made { project: data.clone(), menus: vec![], new: vec![], no_room: vec![] };
    autolink::linked(&mut made.project, steps);
    let mut menus: Vec<String> = vec![];
    for s in steps.iter().filter(|s| !s.menu.is_empty()) {
        if !menus.contains(&s.menu) {
            menus.push(s.menu.clone());
        }
    }
    for menu in menus {
        let mine: Vec<&Step> = steps.iter().filter(|s| s.menu == menu).collect();
        let (named, new): (Vec<&Step>, Vec<&Step>) = mine.into_iter().partition(|s| s.what == "link");
        // (a button that keeps its words looks as it did: on the picture it is shown which it is)
        for s in named.iter().filter(|s| s.was.is_none()) {
            let id = page_id(&menu, s.page.max(1));
            made.new.push((id.clone(), s.button.clone(), s.id.clone()));
            seen(&mut made, &id);
        }
        words(app, &mut made, &menu, &named.into_iter().filter(|s| s.was.is_some()).collect::<Vec<_>>())?;
        let (by_design, by_hand): (Vec<&Step>, Vec<&Step>) = new.into_iter().partition(|s| s.what == "button" && of_design(&made.project, &menu));
        let mut by_hand = by_hand;
        if !by_design.is_empty() {
            match designed(app, &made.project, &menu, &by_design, lang, write) {
                Ok((project, there)) => {
                    made.project = project;
                    made.new.extend(there);
                    seen(&mut made, &menu);
                }
                Err(e) if tools::check_cancelled().is_err() => return Err(e),
                // (a design that cannot take them: as on a menu made by hand)
                Err(_) => by_hand.extend(by_design),
            }
        }
        let mut pages: Vec<i64> = by_hand.iter().map(|s| s.page.max(1)).collect();
        pages.sort_unstable();
        pages.dedup();
        // (a button that turns the page first: it has its place at the foot)
        for page in pages {
            let mut on: Vec<&Step> = by_hand.iter().filter(|s| s.page.max(1) == page).copied().collect();
            on.sort_by_key(|s| s.what != "turn");
            placed(app, &mut made, &menu, page, &on)?;
        }
    }
    Ok(made)
}

fn seen(made: &mut Made, id: &str) {
    if !made.menus.iter().any(|m| m == id) {
        made.menus.push(id.to_string());
    }
}

fn of_design(data: &Json, menu: &str) -> bool {
    let all = data.get("menus").and_then(Json::as_arr);
    all.into_iter().flatten().any(|m| m.get("id").and_then(Json::as_str) == Some(menu) && m.get("design").is_some_and(|d| d.truthy() && d.get("part").and_then(Json::as_str).is_none_or(|p| p == "top")))
}

/// Something measured on a page of a menu as it is drawn
fn on_page<T>(app: &App, data: &Json, id: &str, f: impl FnOnce(&mut crate::menu::MenuBuilder, &Project, &Menu) -> crate::errors::Result<T>) -> Res<Option<T>> {
    let p = app.build(data, false, true, None)?;
    let Some(m) = p.menu(id).cloned() else { return Ok(None) };
    let cx = app.cx();
    cx.tools(|t| t.require(&["ffmpeg", "ffprobe"], true, false, "auto"))?;
    let work = pyos::mkdtemp("oncemore-links-")?;
    let r = cx.builder(&p, &work, false, |mb| f(mb, &p, &m));
    pyos::rmtree(&work);
    Ok(Some(r?))
}

fn write_spot(data: &mut Json, menu: &str, button: &str, s: &Spot, was: i64) {
    if let Some(b) = autolink::button_mut(data, menu, button) {
        // (its picture goes with it)
        let at = |k: &str| number(b.iter().find(|(x, _)| x == k).map(|(_, v)| v));
        let by = (s.x - at("x"), s.y - at("y"));
        if let Some((_, Json::Obj(t))) = b.iter_mut().find(|(k, _)| k == "thumbnail") {
            for (k, d) in [("x", by.0), ("y", by.1)] {
                let v = number(t.iter().find(|(x, _)| x == k).map(|(_, v)| v));
                json::set(t, k, Json::Int(v + d));
            }
        }
        json::set(b, "x", Json::Int(s.x));
        json::set(b, "y", Json::Int(s.y));
        json::set(b, "label", Json::str(&s.label));
        if s.size != was {
            json::set(b, "size", Json::Int(s.size));
        }
    }
}

/// The size a button is drawn in
fn size_in(p: &Menu, button: &str) -> i64 {
    p.buttons.iter().find(|b| b.id == button).map_or(0, |b| b.size.f().round() as i64)
}

/// The buttons that got other words, no wider than there is room for
fn words(app: &App, made: &mut Made, menu: &str, steps: &[&Step]) -> Res<()> {
    let mut pages: Vec<i64> = steps.iter().map(|s| s.page.max(1)).collect();
    pages.sort_unstable();
    pages.dedup();
    for page in pages {
        let mine: Vec<&&Step> = steps.iter().filter(|s| s.page.max(1) == page).collect();
        let ids: Vec<String> = mine.iter().map(|s| s.button.clone()).collect();
        letters(app, &mut made.project, menu, &ids)?;
        let id = page_id(menu, page);
        let Some((spots, sizes)) = on_page(app, &made.project, &id, |mb, _, m| Ok((autolink::fit(mb, m, &ids)?, ids.iter().map(|b| size_in(m, b)).collect::<Vec<_>>())))? else { continue };
        for (((b, s), was), step) in ids.iter().zip(&spots).zip(sizes).zip(&mine) {
            write_spot(&mut made.project, menu, b, s, was);
            made.new.push((id.clone(), b.clone(), step.id.clone()));
        }
        seen(made, &id);
    }
    Ok(())
}

/// New buttons on a menu of a design: set again with them, as "Add them" of a design does for new titles
fn designed(app: &App, data: &Json, menu: &str, steps: &[&Step], lang: &str, write: bool) -> Res<(Json, Vec<(String, String, String)>)> {
    let mut with = data.clone();
    let ids = autolink::put(&mut with, menu, steps);
    for b in &ids {
        if let Some(b) = autolink::button_mut(&mut with, menu, b) {
            json::set(b, "role", Json::str("item"));
        }
    }
    let p = app.build(&designs::bare(&with), false, false, None)?;
    let how = designs::Change { menu: menu.to_string(), lang: lang.to_string(), keep_colors: true, ..Default::default() };
    let mut set = designs::change(&app.cx(), &p, &with, &how, &Fonts::new())?;
    let out = if write {
        designs::write(&app.cx(), &p, &mut set)?;
        designs::put(&with, &set, false)
    } else {
        designs::tried(&app.cx(), &p, &with, &mut set)?
    };
    // (where each is now: a long list has pages, and the menus of a set lead to one another)
    let ways = |data: &Json, all: bool| -> Vec<(String, String, String)> {
        let mut out = vec![];
        for m in data.get("menus").and_then(Json::as_arr).into_iter().flatten() {
            let id = m.get("id").and_then(Json::as_str).unwrap_or("");
            for b in m.get("buttons").and_then(Json::as_arr).into_iter().flatten().filter(|_| all || id == menu) {
                let of = |k: &str| b.get(k).and_then(Json::as_str).unwrap_or("").to_string();
                out.push((page_id(id, number(b.get("page"))), of("id"), of("action")));
            }
        }
        out
    };
    let was: Vec<String> = ways(data, true).into_iter().map(|w| w.2).collect();
    // (the way to the chapters of all the titles stands for the one to a title's)
    let of = |to: &str| steps.iter().find(|s| s.to == to).or(steps.iter().find(|s| to.starts_with("menu:") && s.to.starts_with("menu:"))).map_or(String::new(), |s| s.id.clone());
    let there = ways(&out, false).into_iter().filter(|w| !was.contains(&w.2)).map(|w| (w.0, w.1, of(&w.2))).collect();
    Ok((out, there))
}

/// New buttons on a page of a menu made by hand: whole names, on as many pages as that takes; and where a menu has not
/// so many buttons, their names cut
fn placed(app: &App, made: &mut Made, menu: &str, page: i64, steps: &[&Step]) -> Res<()> {
    let out = made.no_room.len();
    let mut best = made.clone();
    set_out(app, &mut best, menu, page, steps, false)?;
    if best.no_room.len() > out {
        let mut cut = made.clone();
        set_out(app, &mut cut, menu, page, steps, true)?;
        if cut.no_room.len() < best.no_room.len() {
            best = cut;
        }
    }
    *made = best;
    Ok(())
}

/// The new buttons on this page, where there is room; the rest goes on to a page more
fn set_out(app: &App, made: &mut Made, menu: &str, page: i64, steps: &[&Step], tight: bool) -> Res<()> {
    let count = |data: &Json| data.get("menus").and_then(Json::as_arr).into_iter().flatten().find(|m| m.get("id").and_then(Json::as_str) == Some(menu)).map_or((0, 1), |m| (m.get("buttons").and_then(Json::as_arr).map_or(0, Vec::len), number(m.get("pages")).max(1)));
    let (mut at, mut rest) = (page, steps.to_vec());
    let mut how = How { tight, ..How::default() };
    let own = |s: &&Step| s.what == "turn" || s.what == "back";
    let mut turns = vec![];
    for turn in 0..40 {
        tools::check_cancelled()?;
        let (there, pages) = count(&made.project);
        if rest.is_empty() {
            return Ok(());
        }
        let id = page_id(menu, at);
        let whole = try_page(app, &made.project, menu, at, &rest, How { all: true, ..how })?;
        if let Some((project, ids)) = whole.filter(|(_, ids)| ids.len() == rest.len()) {
            made.project = project;
            made.new.extend(ids.into_iter().zip(&rest).map(|(b, s)| (id.clone(), b, s.id.clone())));
            autolink::at_the_end(&mut made.project, menu, &turns);
            seen(made, &id);
            return Ok(());
        }
        // (a page more is only for what opens something; the ways between the pages stay where they belong)
        // (two of the menu's places are for the way there and back)
        if own(&rest[0]) || there + 3 > MOST || turn > 30 {
            break;
        }
        let next = pages + 1;
        let mut more = made.project.clone();
        let (from, ways) = add_page(app, &mut more, menu, if turn == 0 { pages } else { at }, next)?;
        let part = if from == at { try_page(app, &more, menu, at, &rest, how)? } else { None };
        let n = part.as_ref().map_or(0, |(_, ids)| ids.len());
        // (a page more on which the menu could have none of the others: they are set here without it, as many as there is room for)
        if count(part.as_ref().map_or(&more, |(p, _)| p)).0 + 1 > MOST {
            if let Some((project, ids)) = try_page(app, &made.project, menu, at, &rest, how)?.filter(|(_, ids)| !ids.is_empty()) {
                made.project = project;
                rest.drain(..ids.len()).zip(ids).for_each(|(s, b)| made.new.push((id.clone(), b, s.id.clone())));
                seen(made, &id);
            }
            break;
        }
        if let Some((project, ids)) = part.filter(|(_, ids)| !ids.is_empty()) {
            more = project;
            made.new.extend(ids.into_iter().zip(&rest).map(|(b, s)| (id.clone(), b, s.id.clone())));
        } else if turn > 0 {
            break;
        }
        made.project = more;
        for (page, way) in ways {
            made.new.push((page_id(menu, page), way.clone(), String::new()));
            turns.push(way);
        }
        seen(made, &id);
        rest.drain(..n);
        how.same |= n > 0;
        at = next;
    }
    autolink::at_the_end(&mut made.project, menu, &turns);
    made.no_room.extend(rest.iter().map(|s| s.id.clone()));
    Ok(())
}

/// The steps' buttons in places of this page: the project with them, and their ids
fn try_page(app: &App, data: &Json, menu: &str, page: i64, steps: &[&Step], how: How) -> Res<Option<(Json, Vec<String>)>> {
    // (as many as the page and the menu take)
    let there = data.get("menus").and_then(Json::as_arr).into_iter().flatten().find(|m| m.get("id").and_then(Json::as_str) == Some(menu)).and_then(|m| m.get("buttons").and_then(Json::as_arr)).cloned().unwrap_or_default();
    let here = there.iter().filter(|b| matches!(number(b.get("page")), n if n == page || n == 0)).count();
    let p = app.build(data, false, true, None)?;
    let room = autolink::most_on(&p).saturating_sub(here).min(MOST.saturating_sub(there.len()));
    if (how.all && room < steps.len()) || room == 0 {
        return Ok(None);
    }
    let mut out = data.clone();
    let on: Vec<Step> = steps.iter().take(room).map(|s| Step { page, ..(*s).clone() }).collect();
    let mut ids = autolink::put(&mut out, menu, &on.iter().collect::<Vec<_>>());
    letters(app, &mut out, menu, &ids)?;
    let got = on_page(app, &out, &page_id(menu, page), |mb, p, m| {
        // (a way to another page or out of the menu goes to the foot of it)
        let foot = matches!(on[0].what, "turn" | "back");
        let spots = if foot { autolink::at_foot(mb, m, &ids, &on[0].to)? } else { autolink::place(mb, m, &ids, p.menu(menu), how)? };
        Ok((spots, ids.iter().map(|b| size_in(m, b)).collect::<Vec<_>>()))
    })?;
    let Some((spots, sizes)) = got else { return Ok(None) };
    for ((b, s), was) in ids.iter().zip(&spots).zip(sizes) {
        write_spot(&mut out, menu, b, s, was);
    }
    let gone = ids.split_off(spots.len().min(ids.len()));
    autolink::without(&mut out, menu, &gone);
    Ok(Some((out, ids)))
}

/// Menu > Add New Page: the page `next` after `last`, with the ways between the two. Returns `last` and those ways,
/// each with its page.
fn add_page(app: &App, data: &mut Json, menu: &str, last: i64, next: i64) -> Res<(i64, Vec<(i64, String)>)> {
    autolink::paged(data, menu, next);
    let all = data.get("menus").and_then(Json::as_arr).into_iter().flatten().find(|m| m.get("id").and_then(Json::as_str) == Some(menu)).and_then(|m| m.get("buttons").cloned());
    let turned = all.as_ref().and_then(Json::as_arr).into_iter().flatten().any(|b| b.get("action").and_then(Json::as_str) == Some("page:next") && matches!(number(b.get("page")), n if n == 0 || n == last));
    let step = |to: &str, label: &str, page: i64| Step { what: "turn", menu: menu.into(), page, label: label.into(), to: to.into(), ..Default::default() };
    // (both at once: a page without a button is refused)
    let mut ways = vec![(next, step("page:prev", "BACK", next))];
    if !turned {
        ways.push((last, step("page:next", "NEXT", last)));
    }
    let ids: Vec<String> = ways.iter().map(|(_, s)| autolink::put(data, menu, &[s]).remove(0)).collect();
    letters(app, data, menu, &ids)?;
    for ((page, s), id) in ways.iter().zip(&ids) {
        let one = std::slice::from_ref(id);
        let spot = on_page(app, data, &page_id(menu, *page), |mb, _, m| Ok(autolink::at_foot(mb, m, one, &s.to)?.pop().map(|s| (s, size_in(m, id)))))?.flatten();
        if let Some((spot, was)) = spot {
            write_spot(data, menu, id, &spot, was);
        }
    }
    Ok((last, ways.iter().map(|w| w.0).zip(ids).collect()))
}
