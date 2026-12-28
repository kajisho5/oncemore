//! oncemore.navigation: up, down, left and right between a menu's
//! buttons. For a direction, the closest button lying wholly on that side
//! by centre distance, sideways distance counted double; with none there,
//! a wrap to the far side among the buttons of the same column (up, down)
//! or row (left, right); else the button keeps the focus. A button's own
//! `nav` entries always win.

use crate::json::{self, Json};

pub const DIRECTIONS: [&str; 4] = ["up", "down", "left", "right"];

pub type Rect = [f64; 4];

fn center(r: &Rect) -> (f64, f64) {
    ((r[0] + r[2]) / 2.0, (r[1] + r[3]) / 2.0)
}

fn overlap(a0: f64, a1: f64, b0: f64, b1: f64) -> bool {
    a1.min(b1) > a0.max(b0)
}

fn forward(direction: &str, src: &Rect, dst: &Rect) -> Option<(f64, f64)> {
    let beyond = match direction {
        "up" => dst[3] <= src[1],
        "down" => dst[1] >= src[3],
        "left" => dst[2] <= src[0],
        _ => dst[0] >= src[2],
    };
    if !beyond {
        return None;
    }
    let ((sx, sy), (dx, dy)) = (center(src), center(dst));
    let along = match direction {
        "up" => sy - dy,
        "down" => dy - sy,
        "left" => sx - dx,
        _ => dx - sx,
    };
    let side = if direction == "up" || direction == "down" {
        (dx - sx).abs()
    } else {
        (dy - sy).abs()
    };
    Some((along, side))
}

/// Python's tuple order of (float, float, int).
fn tuple_lt(a: (f64, f64, usize), b: (f64, f64, usize)) -> bool {
    for (x, y) in [(a.0, b.0), (a.1, b.1)] {
        if x != y {
            return x < y;
        }
    }
    a.2 < b.2
}

fn neighbour(direction: &str, i: usize, rects: &[Rect]) -> usize {
    let mut best: Option<((f64, f64, usize), usize)> = None;
    for (j, r) in rects.iter().enumerate() {
        if j == i {
            continue;
        }
        let Some(f) = forward(direction, &rects[i], r) else {
            continue;
        };
        let score = (f.0 + 2.0 * f.1, f.1, j);
        if best.is_none_or(|b| tuple_lt(score, b.0)) {
            best = Some((score, j));
        }
    }
    if let Some((_, j)) = best {
        return j;
    }
    let src = &rects[i];
    let vertical = direction == "up" || direction == "down";
    let mut cands: Vec<(f64, f64, usize)> = Vec::new();
    for (j, r) in rects.iter().enumerate() {
        if j == i {
            continue;
        }
        let aligned = if vertical {
            overlap(src[0], src[2], r[0], r[2])
        } else {
            overlap(src[1], src[3], r[1], r[3])
        };
        if !aligned {
            continue;
        }
        let ((sx, sy), (cx, cy)) = (center(src), center(r));
        let key = match direction {
            "down" => cy,
            "up" => -cy,
            "right" => cx,
            _ => -cx,
        };
        let side = if vertical {
            (cx - sx).abs()
        } else {
            (cy - sy).abs()
        };
        cands.push((key, side, j));
    }
    let mut out: Option<(f64, f64, usize)> = None;
    for c in cands {
        if out.is_none_or(|o| tuple_lt(c, o)) {
            out = Some(c);
        }
    }
    out.map(|c| c.2).unwrap_or(i)
}

/// compute(buttons): each button (id, rect, overrides) -> {direction: id}.
pub fn compute(buttons: &[(Json, Rect, Json)]) -> Json {
    let rects: Vec<Rect> = buttons.iter().map(|b| b.1).collect();
    let mut result: Vec<(String, Json)> = Vec::new();
    for (i, (id, _, overrides)) in buttons.iter().enumerate() {
        let mut nav = Vec::new();
        for d in DIRECTIONS {
            let own = if overrides.truthy() {
                overrides.get(d)
            } else {
                None
            };
            let to = match own {
                Some(v) => v.clone(),
                None => buttons[neighbour(d, i, &rects)].0.clone(),
            };
            nav.push((d.to_string(), to));
        }
        json::set(&mut result, &id.to_str(), Json::Obj(nav));
    }
    Json::Obj(result)
}

/// A button the left and right keys never stop at, though it stands in a row with others
pub struct Passed {
    pub button: usize,
    /// the two the keys go between, past it
    pub from: usize,
    pub to: usize,
    /// all of the row, from left to right
    pub row: Vec<usize>,
}

/// The buttons `compute`'s left and right pass over (DECISIONS §578). Only an entry of a button's own can: the
/// nearest one lies between. A row: buttons beside each other by half the height of the lower one or more.
pub fn passed_over(buttons: &[(Json, Rect, Json)]) -> Vec<Passed> {
    let own = |i: usize, d: &str| buttons[i].2.get(d).and_then(|v| buttons.iter().position(|b| json::py_eq(&b.0, v)));
    if !(0..buttons.len()).any(|i| own(i, "left").or(own(i, "right")).is_some()) {
        return vec![];
    }
    let rects: Vec<Rect> = buttons.iter().map(|b| b.1).collect();
    let to = |i: usize, d: &str| match buttons[i].2.get(d) {
        Some(_) => own(i, d),
        None => Some(neighbour(d, i, &rects)),
    };
    let beside = |a: &Rect, b: &Rect| a[3].min(b[3]) - a[1].max(b[1]) >= (a[3] - a[1]).min(b[3] - b[1]) / 2.0;
    let mut out = vec![];
    for i in 0..buttons.len() {
        let mut row: Vec<usize> = (0..buttons.len()).filter(|&j| j == i || beside(&rects[i], &rects[j])).collect();
        row.sort_by(|&a, &b| center(&rects[a]).0.total_cmp(&center(&rects[b]).0));
        if row.iter().any(|&j| j != i && (to(j, "left") == Some(i) || to(j, "right") == Some(i))) {
            continue;
        }
        let (n, at) = (row.len(), |j: usize| row.iter().position(|&x| x == j));
        let here = at(i).unwrap_or(0);
        // (from one of the row to another of it, round its end too, with this one on the way)
        let past = [("right", 1), ("left", n - 1)].iter().find_map(|&(d, step)| {
            row.iter().enumerate().find_map(|(k, &j)| {
                let end = own(j, d).filter(|&x| x != j && j != i).and_then(&at)?;
                let mut x = (k + step) % n;
                while x != end && x != here {
                    x = (x + step) % n;
                }
                (x == here && end != here).then(|| (j, row[end]))
            })
        });
        if let Some((from, to)) = past {
            out.push(Passed { button: i, from, to, row });
        }
    }
    out
}
