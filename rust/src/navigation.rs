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
