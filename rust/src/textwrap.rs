//! textwrap.wrap and textwrap.fill as argparse's help formatter calls them
//! (TextWrapper's defaults: tabs expanded, whitespace made spaces, long
//! words broken, words broken after their hyphens, spaces at a line's ends
//! dropped). Lengths are counted in characters, as Python counts a str.
//!
//! `chunks` is TextWrapper.wordsep_re.split, worked out by hand from the
//! regular expression (rust/src/regex.rs has no look-arounds): at each
//! place, a run of whitespace; else an em-dash (two or more "-" after a
//! word character or punctuation and before a word character); else the
//! shortest run of non-whitespace that ends at a hyphen between letters, at
//! whitespace or the end, or before an em-dash.

use crate::unicode;

fn ws(c: char) -> bool {
    matches!(c, '\t' | '\n' | '\x0b' | '\x0c' | '\r' | ' ')
}

/// `[\w!"'&.,?]`
fn word_punct(c: char) -> bool {
    unicode::word(c) || "!\"'&.,?".contains(c)
}

/// `[^\d\W]`: a word character that is not a digit
fn letter(c: char) -> bool {
    unicode::word(c) && unicode::decimal(c).is_none()
}

fn at(t: &[char], i: usize) -> Option<char> {
    t.get(i).copied()
}

/// `-{2,}\w` at `i`
fn em_dash_at(t: &[char], i: usize) -> Option<usize> {
    let mut k = i;
    while at(t, k) == Some('-') {
        k += 1;
    }
    if k - i >= 2 && at(t, k).is_some_and(unicode::word) {
        Some(k)
    } else {
        None
    }
}

/// wordsep_re.split(text) without its empty strings.
pub fn chunks(text: &[char]) -> Vec<Vec<char>> {
    let n = text.len();
    let mut out = Vec::new();
    let mut i = 0;
    while i < n {
        let end;
        if ws(text[i]) {
            let mut j = i;
            while j < n && ws(text[j]) {
                j += 1;
            }
            end = j;
        } else if let (true, Some(k)) = (i > 0 && word_punct(text[i - 1]), em_dash_at(text, i)) {
            end = k;
        } else {
            let mut j = i + 1;
            loop {
                // a hyphen between letters: (?<=lt{2}-) or (?<=lt-lt-), then (?=lt-?lt)
                if at(text, j) == Some('-') {
                    let behind = (j >= 2 && letter(text[j - 2]) && letter(text[j - 1]))
                        || (j >= 3 && letter(text[j - 3]) && text[j - 2] == '-' && letter(text[j - 1]));
                    let ahead = at(text, j + 1).is_some_and(letter)
                        && (at(text, j + 2).is_some_and(letter)
                            || (at(text, j + 2) == Some('-') && at(text, j + 3).is_some_and(letter)));
                    if behind && ahead {
                        end = j + 1;
                        break;
                    }
                }
                if j == n || ws(text[j]) {
                    end = j;
                    break;
                }
                if word_punct(text[j - 1]) && em_dash_at(text, j).is_some() {
                    end = j;
                    break;
                }
                j += 1;
            }
        }
        out.push(text[i..end].to_vec());
        i = end;
    }
    out
}

fn blank(chunk: &[char]) -> bool {
    chunk.iter().all(|c| unicode::space(*c))
}

/// TextWrapper(width, initial_indent, subsequent_indent).wrap(text)
/// `keep_empty`: before Python 3.13.11 a long word at a full line still
/// put its empty first piece on that line, so the space before it stayed.
pub fn wrap_indented(text: &str, width: i64, initial: &str, subsequent: &str, keep_empty: bool) -> Vec<String> {
    // (_munge_whitespace: tabs expanded, then each whitespace a space)
    let expanded = expandtabs(text);
    let munged: Vec<char> = expanded.chars().map(|c| if ws(c) { ' ' } else { c }).collect();
    let mut chunks = chunks(&munged);
    chunks.reverse();
    let mut lines: Vec<String> = Vec::new();
    while !chunks.is_empty() {
        let mut cur: Vec<Vec<char>> = Vec::new();
        let mut cur_len: i64 = 0;
        let indent = if lines.is_empty() { initial } else { subsequent };
        let width = width - indent.chars().count() as i64;
        if blank(chunks.last().unwrap()) && !lines.is_empty() {
            chunks.pop();
        }
        while let Some(last) = chunks.last() {
            let l = last.len() as i64;
            if cur_len + l <= width {
                cur_len += l;
                cur.push(chunks.pop().unwrap());
            } else {
                break;
            }
        }
        let space_left = if width < 1 { 1 } else { width - cur_len };
        if chunks.last().is_some_and(|c| c.len() as i64 > width) && (keep_empty || space_left > 0) {
            // _handle_long_word
            let chunk = chunks.last().unwrap().clone();
            let mut end = space_left as usize;
            if chunk.len() as i64 > space_left {
                let hyphen = chunk[..end.min(chunk.len())].iter().rposition(|c| *c == '-');
                if let Some(h) = hyphen {
                    if h > 0 && chunk[..h].iter().any(|c| *c != '-') {
                        end = h + 1;
                    }
                }
            }
            let end = end.min(chunk.len());
            cur.push(chunk[..end].to_vec());
            *chunks.last_mut().unwrap() = chunk[end..].to_vec();
        }
        if cur.last().is_some_and(|c| blank(c)) {
            cur.pop();
        }
        if !cur.is_empty() {
            let mut line = indent.to_string();
            for c in cur {
                line.extend(c);
            }
            lines.push(line);
        }
    }
    lines
}

/// textwrap.wrap(text, width)
pub fn wrap(text: &str, width: i64, keep_empty: bool) -> Vec<String> {
    wrap_indented(text, width, "", "", keep_empty)
}

/// textwrap.fill(text, width, initial_indent=indent, subsequent_indent=indent)
pub fn fill(text: &str, width: i64, indent: &str, keep_empty: bool) -> String {
    wrap_indented(text, width, indent, indent, keep_empty).join("\n")
}

/// str.expandtabs() (tab size 8; a line break starts the column again)
fn expandtabs(text: &str) -> String {
    let mut out = String::new();
    let mut col = 0;
    for c in text.chars() {
        match c {
            '\t' => {
                let n = 8 - col % 8;
                out.extend(std::iter::repeat_n(' ', n));
                col += n;
            }
            '\n' | '\r' => {
                out.push(c);
                col = 0;
            }
            _ => {
                out.push(c);
                col += 1;
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn split(s: &str) -> Vec<String> {
        chunks(&s.chars().collect::<Vec<_>>()).into_iter().map(|c| c.into_iter().collect()).collect()
    }

    #[test]
    fn hyphens_and_dashes() {
        assert_eq!(split("comma-separated keys"), ["comma-", "separated", " ", "keys"]);
        assert_eq!(split("a--b x"), ["a", "--", "b", " ", "x"]);
        assert_eq!(split("1-pass 0.05-0.95"), ["1-pass", " ", "0.05-0.95"]);
        assert_eq!(split("--edge-start"), ["--edge-", "start"]);
        assert_eq!(wrap("the quick brown fox", 9, false), ["the quick", "brown fox"]);
        assert_eq!(wrap("abcdefghij", 4, false), ["abcd", "efgh", "ij"]);
    }
}
