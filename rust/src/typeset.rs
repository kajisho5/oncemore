//! oncemore.typeset: a menu text's lines broken to fit a box, with the
//! Japanese rules for where a line may not start or end (kinsoku).
//! Measuring is the caller's: `measure(s)` is the width of `s`.

/// A line does not start with these (JIS X 4051's line-start prohibited
/// classes, without the optional ones).
pub const NO_START: &str = concat!(
    "、。，．,.:;?!：；？！‼⁇⁈⁉・゠–〜～ー",
    ")]}）〕］｝〉》」』】〙〗〟’”»",
    "ヽヾゝゞ々〻",
    "ぁぃぅぇぉっゃゅょゎゕゖァィゥェォッャュョヮヵヶㇰㇱㇲㇳㇴㇵㇶㇷㇸㇹㇺㇻㇼㇽㇾㇿ",
    "%‰℃°′″"
);
/// ... and does not end with these (opening brackets).
pub const NO_END: &str = "([{（〔［｛〈《「『【〘〖〝‘“«";

/// A character set solid (CJK): a line may break before or after it.
pub fn wide(ch: char) -> bool {
    let cp = ch as u32;
    (0x2E80..=0x9FFF).contains(&cp)
        || (0xAC00..=0xD7AF).contains(&cp)
        || (0xF900..=0xFAFF).contains(&cp)
        || (0xFE30..=0xFE4F).contains(&cp)
        || (0xFF00..=0xFFEF).contains(&cp)
        || (0x20000..=0x3FFFF).contains(&cp)
}

fn pieces(line: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut word = String::new();
    for ch in line.chars() {
        if ch == ' ' || wide(ch) {
            if !word.is_empty() {
                out.push(std::mem::take(&mut word));
            }
            out.push(ch.to_string());
        } else {
            word.push(ch);
        }
    }
    if !word.is_empty() {
        out.push(word);
    }
    out
}

fn split_long(piece: &str, measure: &dyn Fn(&str) -> f64, width: f64) -> Vec<String> {
    let mut out = Vec::new();
    let mut cur = String::new();
    for ch in piece.chars() {
        if !cur.is_empty() && measure(&format!("{cur}{ch}")) > width {
            out.push(std::mem::take(&mut cur));
        }
        cur.push(ch);
    }
    if !cur.is_empty() {
        out.push(cur);
    }
    out
}

/// The width that keeps every word of `text` whole: in a narrower one `wrap` breaks inside a word.
pub fn widest(text: &str, measure: &dyn Fn(&str) -> f64) -> f64 {
    text.split('\n').flat_map(pieces).map(|p| measure(&p)).fold(0.0, f64::max)
}

/// wrap(text, measure, width): `text` broken to fit `width` (None or not
/// above 0: as it is).
pub fn wrap(text: &str, measure: &dyn Fn(&str) -> f64, width: Option<f64>) -> String {
    let width = match width {
        Some(w) if w > 0.0 => w,
        _ => return text.to_string(),
    };
    let mut out: Vec<String> = Vec::new();
    for line in text.split('\n') {
        let mut ps: Vec<String> = Vec::new();
        for p in pieces(line) {
            if measure(&p) > width {
                ps.extend(split_long(&p, measure, width));
            } else {
                ps.push(p);
            }
        }
        let mut rows: Vec<String> = Vec::new();
        let mut cur: Vec<String> = Vec::new();
        for p in ps {
            if !cur.is_empty() && p != " " && measure(&(cur.concat() + &p)) > width {
                let mut carry: Vec<String> = Vec::new();
                let mut head = p.clone();
                while cur.len() > 1 && NO_START.contains(head.chars().next().unwrap()) {
                    head = cur.pop().unwrap();
                    carry.insert(0, head.clone());
                }
                while cur.len() > 1 && NO_END.contains(cur.last().unwrap().chars().last().unwrap()) {
                    carry.insert(0, cur.pop().unwrap());
                }
                rows.push(cur.concat().trim_end_matches(' ').to_string());
                cur = carry;
            }
            if p == " " && cur.is_empty() {
                continue;
            }
            cur.push(p);
        }
        rows.push(cur.concat().trim_end_matches(' ').to_string());
        out.extend(rows);
    }
    out.join("\n")
}

// -- vertical text (step 8a, DECISIONS §419) ------------------------------------

/// VERTICAL: characters drawn as their vertical presentation forms (the
/// Vertical Forms and CJK Compatibility Forms blocks) when the font has them
pub const VERTICAL: [(char, char); 33] = [
    ('、', '︑'), ('。', '︒'), ('，', '︐'), ('：', '︓'), ('；', '︔'),
    ('！', '︕'), ('？', '︖'), ('〖', '︗'), ('〗', '︘'), ('…', '︙'),
    ('‥', '︰'), ('—', '︱'), ('―', '︱'), ('ー', '︱'), ('–', '︲'),
    ('（', '︵'), ('）', '︶'), ('｛', '︷'), ('｝', '︸'), ('〔', '︹'),
    ('〕', '︺'), ('【', '︻'), ('】', '︼'), ('《', '︽'), ('》', '︾'),
    ('〈', '︿'), ('〉', '﹀'), ('「', '﹁'), ('」', '﹂'), ('『', '﹃'),
    ('』', '﹄'), ('［', '﹇'), ('］', '﹈'),
];

/// SMALL_KANA: they sit in the upper right of their square in vertical text
pub const SMALL_KANA: &str = "ぁぃぅぇぉっゃゅょゎゕゖァィゥェォッャュョヮヵヶ";

/// vertical_char(ch, has_glyph): the character drawn for `ch` in vertical
/// text, its vertical form when the font has one
pub fn vertical_char<E>(ch: char, has_glyph: &dyn Fn(char) -> Result<bool, E>) -> Result<char, E> {
    match VERTICAL.iter().find(|(k, _)| *k == ch) {
        Some(&(_, v)) if has_glyph(v)? => Ok(v),
        _ => Ok(ch),
    }
}
