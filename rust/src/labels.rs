//! How a generated chapter menu fits its labels to their room (project's
//! _fit_label, _fit_apart, _label_lines, _cut_middle, _ends and
//! silencechapters' _width, _fit, _cut_to, ellipsized, right_to_left).
//!
//! The menu font is the host's: `Font` is the one the build measured with,
//! as its advances, kerning and line metrics (a recorded font in the parity
//! cases), or none, when the labels are measured with silencechapters'
//! estimate. Reading a TrueType file is not ported (fontfaces).

use std::collections::HashMap;

use crate::json::Json;
use crate::typeset;
use crate::unicode;

/// A menu font as the labels need it: fontfaces.Font's glyph advances,
/// pair kerning and hhea metrics, glyphs being the characters themselves.
#[derive(Clone, Debug)]
pub struct Font {
    pub upem: f64,
    pub advances: HashMap<char, f64>,
    pub default: f64,
    pub kern: HashMap<(char, char), f64>,
    pub extent: (f64, f64),
    pub line_height: f64,
}

impl Font {
    /// From the case's {"upem", "advances", "default", "kern", "extent", "line_height"}.
    pub fn from_json(v: &Json) -> Option<Font> {
        if !v.truthy() {
            return None;
        }
        let mut advances = HashMap::new();
        if let Some(Json::Obj(items)) = v.get("advances") {
            for (k, x) in items {
                if let Some(c) = k.chars().next() {
                    advances.entry(c).or_insert(x.f());
                }
            }
        }
        let mut kern = HashMap::new();
        if let Some(Json::Obj(items)) = v.get("kern") {
            for (k, x) in items {
                let cs: Vec<char> = k.chars().collect();
                if cs.len() == 2 {
                    kern.entry((cs[0], cs[1])).or_insert(x.f());
                }
            }
        }
        let pair = v
            .get("extent")
            .and_then(|e| e.as_arr())
            .map(|a| (a[0].f(), a[1].f()));
        Some(Font {
            upem: v.get("upem").map(Json::f).unwrap_or(1000.0),
            advances,
            default: v.get("default").map(Json::f).unwrap_or(600.0),
            kern,
            extent: pair.unwrap_or((1.0, 0.3)),
            line_height: v.get("line_height").map(Json::f).unwrap_or(1.3),
        })
    }

    fn advance(&self, c: char) -> f64 {
        *self.advances.get(&c).unwrap_or(&self.default)
    }

    fn kerning(&self, a: char, b: char) -> f64 {
        *self.kern.get(&(a, b)).unwrap_or(&0.0)
    }

    /// The width of one line (Font.offsets(text, size)[1]).
    pub fn width(&self, text: &[char], size: f64) -> f64 {
        let scale = size / self.upem;
        let mut x = 0.0;
        let mut prev: Option<char> = None;
        for &c in text {
            if let Some(p) = prev {
                x += self.kerning(p, c) * scale;
                x += 0.0;
            }
            x += self.advance(c) * scale;
            prev = Some(c);
        }
        x
    }

    /// Font.cut_widths(text, size, tail): the width of text[:k] + tail for each k.
    pub fn cut_widths(&self, text: &[char], size: f64, tail: &[char]) -> Vec<f64> {
        let scale = size / self.upem;
        let mut out = Vec::with_capacity(text.len() + 1);
        let mut x = 0.0;
        let mut prev: Option<char> = None;
        for k in 0..=text.len() {
            if k > 0 {
                let g = text[k - 1];
                if let Some(p) = prev {
                    x += self.kerning(p, g) * scale;
                    x += 0.0;
                }
                x += self.advance(g) * scale;
                prev = Some(g);
            }
            let (mut w, mut p) = (x, prev);
            for &g in tail {
                if let Some(q) = p {
                    w += self.kerning(q, g) * scale;
                    w += 0.0;
                }
                w += self.advance(g) * scale;
                p = Some(g);
            }
            out.push(w);
        }
        out
    }
}

/// sum() of floats, as the Python that runs the parity cases adds them:
/// one after the other (3.11), or with Neumaier's compensation (3.12 on).
pub fn py_sum(values: impl Iterator<Item = f64>, compensated: bool) -> f64 {
    let mut f = 0.0f64;
    if !compensated {
        for x in values {
            f += x;
        }
        return f;
    }
    let mut c = 0.0f64;
    for x in values {
        let t = f + x;
        if f.abs() >= x.abs() {
            c += (f - t) + x;
        } else {
            c += (x - t) + f;
        }
        f = t;
    }
    if c != 0.0 && c.is_finite() {
        f += c;
    }
    f
}

/// What the labels are measured with: the menu font (or none) and the
/// squeeze of the menu's picture into its grid (disc.width / display width).
pub struct Measure<'a> {
    pub font: Option<&'a Font>,
    pub squeeze: f64,
    pub compensated: bool,
}

fn rstrip(s: &[char]) -> &[char] {
    let mut k = s.len();
    while k > 0 && unicode::space(s[k - 1]) {
        k -= 1;
    }
    &s[..k]
}

fn strip(s: &[char]) -> &[char] {
    let s = rstrip(s);
    let mut i = 0;
    while i < s.len() && unicode::space(s[i]) {
        i += 1;
    }
    &s[i..]
}

fn cat(parts: &[&[char]]) -> Vec<char> {
    parts.iter().flat_map(|p| p.iter().copied()).collect()
}

const DOTS: [char; 3] = ['.', '.', '.'];

/// silencechapters.right_to_left
pub fn right_to_left(text: &[char]) -> bool {
    for &c in text {
        match unicode::strong(c) {
            Some(r) => return r,
            None => continue,
        }
    }
    false
}

/// silencechapters.ellipsized
pub fn ellipsized(text: &[char], k: usize) -> Vec<char> {
    let k = k.min(text.len());
    if right_to_left(text) {
        cat(&[&DOTS, rstrip(&text[..k])])
    } else {
        cat(&[rstrip(&text[..k]), &DOTS])
    }
}

impl Measure<'_> {
    /// silencechapters._width
    pub fn width(&self, text: &[char], size: f64) -> f64 {
        if let Some(f) = self.font {
            return f.width(text, size) * self.squeeze;
        }
        let em = py_sum(
            text.iter().map(|&c| {
                if c as u32 > 0x2E7F {
                    1.0
                } else if c == ' ' {
                    0.25
                } else {
                    0.62
                }
            }),
            self.compensated,
        );
        em * size * self.squeeze
    }

    /// silencechapters._cut_to
    pub fn cut_to(&self, text: &[char], room: f64, size: f64) -> Vec<char> {
        let (mut lo, mut hi) = (1usize, text.len());
        while lo < hi {
            let mid = (lo + hi) / 2;
            if self.width(&text[..mid], size) > room {
                hi = mid;
            } else {
                lo = mid + 1;
            }
        }
        text[..(lo + 1).min(text.len())].to_vec()
    }

    /// silencechapters._fit (project._fit_label)
    pub fn fit(&self, text: &[char], width: f64, size: f64) -> Vec<char> {
        if self.width(text, size) <= width {
            return text.to_vec();
        }
        let rtl = right_to_left(text);
        if let Some(f) = self.font {
            let widths: Vec<f64> = if rtl {
                f.cut_widths(&cat(&[&DOTS, text]), size, &[])[3..].to_vec()
            } else {
                f.cut_widths(text, size, &DOTS)
            };
            let mut k = text.len();
            while k > 0 && widths[k] * self.squeeze > width {
                k -= 1;
            }
            return ellipsized(text, k);
        }
        let text = if text.len() > 120 {
            self.cut_to(text, width + size, size)
        } else {
            text.to_vec()
        };
        let mut k = text.len();
        while k > 0 {
            let t = if rtl {
                cat(&[&DOTS, &text[..k]])
            } else {
                cat(&[&text[..k], &DOTS])
            };
            if self.width(&t, size) <= width {
                break;
            }
            k -= 1;
        }
        ellipsized(&text, k)
    }

    /// project._wrap_label: typeset.wrap measured with the label's width.
    pub fn wrap(&self, text: &[char], width: f64, size: f64) -> Vec<char> {
        let s: String = text.iter().collect();
        let m = |x: &str| self.width(&x.chars().collect::<Vec<_>>(), size);
        let wrapped = typeset::wrap(&s, &m, Some(width));
        whole_bracket(&wrapped, text, &m, width)
    }

    /// project._fits_lines
    pub fn fits_lines(&self, text: &[char], width: f64, size: f64, lines: i64) -> bool {
        if lines <= 1 {
            return self.width(text, size) <= width;
        }
        let w = self.wrap(text, width, size);
        (w.iter().filter(|&&c| c == '\n').count() as i64 + 1) <= lines
    }

    /// project._label_lines
    pub fn label_lines(&self, text: &[char], width: f64, size: f64, lines: i64) -> Vec<char> {
        if lines <= 1 {
            return self.fit(text, width, size);
        }
        if self.fits_lines(text, width, size, lines) {
            return text.to_vec();
        }
        // (broken where a person broke it: each line cut on its own; §455)
        let rows: Vec<&[char]> = text.split(|&c| c == '\n').collect();
        if rows.len() as i64 == lines {
            let mut out: Vec<char> = Vec::new();
            for (i, x) in rows.iter().enumerate() {
                if i > 0 {
                    out.push('\n');
                }
                out.extend(self.fit(x, width, size));
            }
            return out;
        }
        let rtl = right_to_left(text);
        let with = |x: &[char]| if rtl { cat(&[&DOTS, x]) } else { cat(&[x, &DOTS]) };
        let text = longest(text, |x| self.fits_lines(&with(x), width, size, lines));
        let mut k = text.len();
        while k > 0 && !self.fits_lines(&with(&text[..k]), width, size, lines) {
            k -= 1;
        }
        ellipsized(&text, k)
    }

    /// project._cut_middle: the start, "..." and the end from `at`, or None.
    pub fn cut_middle(
        &self,
        text: &[char],
        at: usize,
        width: f64,
        size: f64,
        keep: usize,
        lines: i64,
    ) -> Option<Vec<char>> {
        let at = at.min(text.len());
        let tail = strip(&text[at..]).to_vec();
        let mut head = rstrip(&text[..at]).to_vec();
        let font = if lines <= 1 { self.font } else { None };
        if let (Some(f), false) = (font, tail.is_empty()) {
            let widths = f.cut_widths(&head, size, &cat(&[&DOTS, &tail]));
            let mut k = head.len();
            while k > 0 && (unicode::space(head[k - 1]) || widths[k] * self.squeeze > width) {
                k -= 1;
            }
            head.truncate(k);
            return if head.len() >= keep.max(1) {
                Some(cat(&[&head, &DOTS, &tail]))
            } else {
                None
            };
        }
        let joined = |h: &[char]| cat(&[h, &DOTS, &tail]);
        head = longest(&head, |x| self.fits_lines(&joined(x), width, size, lines));
        while !head.is_empty() && !self.fits_lines(&joined(&head), width, size, lines) {
            head.truncate(head.len() - 1);
            head = rstrip(&head).to_vec();
        }
        if head.len() >= keep.max(1) && !tail.is_empty() {
            Some(joined(&head))
        } else {
            None
        }
    }

    /// project._fit_apart: one page's labels, names cut to the same label
    /// cut in the middle instead.
    pub fn fit_apart(&self, texts: &[Vec<char>], width: f64, size: f64, lines: i64) -> Vec<Vec<char>> {
        let mut labels: Vec<Vec<char>> = texts
            .iter()
            .map(|t| self.label_lines(t, width, size, lines))
            .collect();
        // {label: {text: [indexes]}}, in the order first seen
        let mut same: Vec<(Vec<char>, Vec<(Vec<char>, Vec<usize>)>)> = Vec::new();
        for (i, (t, lab)) in texts.iter().zip(labels.iter()).enumerate() {
            if lab != t {
                let g = match same.iter().position(|(l, _)| l == lab) {
                    Some(p) => p,
                    None => {
                        same.push((lab.clone(), vec![]));
                        same.len() - 1
                    }
                };
                let group = &mut same[g].1;
                match group.iter_mut().find(|(x, _)| x == t) {
                    Some((_, v)) => v.push(i),
                    None => group.push((t.clone(), vec![i])),
                }
            }
        }
        for (_, group) in &same {
            if group.len() < 2 {
                continue;
            }
            let full: Vec<&Vec<char>> = group.iter().map(|(t, _)| t).collect();
            let prefix = common_prefix(&full);
            let shortest = full.iter().map(|t| t.len()).min().unwrap();
            let mut at = prefix.min(shortest as i64 - 1);
            let first = full[0];
            let space = [' ', '\u{3000}']
                .iter()
                .map(|&c| rfind(first, c, at))
                .max()
                .unwrap();
            if space >= 0 && at - space <= 8 {
                at = space + 1;
            }
            let mut made: Vec<Option<Vec<char>>> = Vec::new();
            for t in &full {
                let start = 0.max(at.min(t.len() as i64 - 1)) as usize;
                let mut lab = self.cut_middle(t, start, width, size, 1, lines);
                if lab.is_none() {
                    'found: for keep in [start.min(4), 1] {
                        for i in start + 1..t.len() {
                            if let Some(x) = self.cut_middle(t, i, width, size, keep, lines) {
                                if !x.is_empty() {
                                    lab = Some(x);
                                    break 'found;
                                }
                            }
                        }
                    }
                }
                made.push(lab);
            }
            if made.iter().all(|m| m.is_some()) {
                let distinct = {
                    let mut seen: Vec<&Vec<char>> = Vec::new();
                    for m in made.iter().flatten() {
                        if !seen.contains(&m) {
                            seen.push(m);
                        }
                    }
                    seen.len()
                };
                if distinct > 1 {
                    for ((_, idx), lab) in group.iter().zip(made.iter()) {
                        for &i in idx {
                            labels[i] = lab.clone().unwrap();
                        }
                    }
                }
            }
        }
        labels
    }

    /// project._ends: past 120 characters, the text's first characters
    /// wider than `room` and its last ones as wide.
    pub fn ends(&self, text: &[char], room: f64, size: f64) -> Vec<char> {
        if text.len() <= 120 {
            return text.to_vec();
        }
        let head = self.cut_to(text, room, size);
        let rev: Vec<char> = text.iter().rev().copied().collect();
        let mut tail = self.cut_to(&rev, room, size);
        tail.reverse();
        if head.len() + tail.len() >= text.len() {
            text.to_vec()
        } else {
            cat(&[&head, &tail])
        }
    }
}

/// str.rfind(c, 0, end), -1 when not there (an end below 0 counts from the end).
fn rfind(s: &[char], c: char, end: i64) -> i64 {
    let n = s.len() as i64;
    let end = if end < 0 { (n + end).max(0) } else { end.min(n) };
    (0..end).rev().find(|&i| s[i as usize] == c).unwrap_or(-1)
}

/// len(os.path.commonprefix(texts))
fn common_prefix(texts: &[&Vec<char>]) -> i64 {
    let min = texts.iter().min().unwrap();
    let max = texts.iter().max().unwrap();
    let mut k = 0;
    while k < min.len() && k < max.len() && min[k] == max[k] {
        k += 1;
    }
    k as i64
}

/// project._longest: past 120 characters, `text` cut by halves to one
/// character more than the longest start that fits.
pub fn longest(text: &[char], fits: impl Fn(&[char]) -> bool) -> Vec<char> {
    if text.len() <= 120 {
        return text.to_vec();
    }
    let (mut lo, mut hi) = (0usize, text.len());
    while lo < hi {
        let mid = (lo + hi).div_ceil(2);
        if fits(&text[..mid]) {
            lo = mid;
        } else {
            hi = mid - 1;
        }
    }
    text[..(lo + 1).min(text.len())].to_vec()
}

const BRACKETS: [(char, char); 11] = [
    ('『', '』'),
    ('「', '」'),
    ('（', '）'),
    ('(', ')'),
    ('【', '】'),
    ('〈', '〉'),
    ('《', '》'),
    ('［', '］'),
    ('[', ']'),
    ('〔', '〕'),
    ('“', '”'),
];

/// project._whole_bracket: a break inside brackets moved before them when
/// the rest fits the second line (DECISIONS §447).
fn whole_bracket(
    wrapped: &str,
    text: &[char],
    measure: &dyn Fn(&str) -> f64,
    width: f64,
) -> Vec<char> {
    let as_is = || wrapped.chars().collect::<Vec<_>>();
    let rows: Vec<&str> = wrapped.split('\n').collect();
    if rows.len() != 2 || text.contains(&'\n') {
        return as_is();
    }
    let first: Vec<char> = rows[0].chars().collect();
    for (i, ch) in first.iter().enumerate() {
        let Some((_, close)) = BRACKETS.iter().find(|(open, _)| open == ch) else {
            continue;
        };
        if first[i..].contains(close) {
            continue;
        }
        let head: String = first[..i].iter().collect();
        let head = head.trim_end_matches(' ');
        let rest: String = text.get(i..).unwrap_or(&[]).iter().collect();
        if !head.is_empty() && text.get(..i) == Some(&first[..i]) && measure(&rest) <= width {
            return format!("{head}\n{rest}").chars().collect();
        }
        break;
    }
    as_is()
}
