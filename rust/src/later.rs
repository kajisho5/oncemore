//! oncemore.later: a job started later, at a time of day (DECISIONS §233):
//! the time read ("HH:MM", today or tomorrow), and the wait, which a
//! stopped job ends at once. The clock, the sleep and the local time zone
//! (a naive time's timestamp) are the caller's (DECISIONS §413).

use crate::errors::{oncemore, raise, Result};
use crate::json::Json;
use crate::py;
use crate::tools::check_cancelled;
use crate::unicode;

pub const TICK: f64 = 0.5;

/// A naive datetime (datetime.datetime without a zone).
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct DateTime {
    pub year: i64,
    pub month: i64,
    pub day: i64,
    pub hour: i64,
    pub minute: i64,
    pub second: i64,
    pub micro: i64,
}

fn leap(y: i64) -> bool {
    y % 4 == 0 && (y % 100 != 0 || y % 400 == 0)
}

fn days_in(y: i64, m: i64) -> i64 {
    match m {
        2 if leap(y) => 29,
        2 => 28,
        4 | 6 | 9 | 11 => 30,
        _ => 31,
    }
}

impl DateTime {
    /// datetime.isoformat()
    pub fn isoformat(&self) -> String {
        let mut s = format!(
            "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}",
            self.year, self.month, self.day, self.hour, self.minute, self.second
        );
        if self.micro != 0 {
            s += &format!(".{:06}", self.micro);
        }
        s
    }

    /// + timedelta(days=1)
    pub fn next_day(&self) -> Result<DateTime> {
        let mut d = *self;
        d.day += 1;
        if d.day > days_in(d.year, d.month) {
            d.day = 1;
            d.month += 1;
            if d.month > 12 {
                d.month = 1;
                d.year += 1;
            }
        }
        if d.year > 9999 {
            return raise("OverflowError", "date value out of range");
        }
        Ok(d)
    }
}

/// `\s*(\d{1,2}):(\d{2})\s*`, whole: the hour and the minute
fn hhmm(text: &str) -> Option<(i64, i64)> {
    let s: Vec<char> = text.chars().collect();
    let mut i = 0;
    while i < s.len() && unicode::space(s[i]) {
        i += 1;
    }
    let digits = |from: usize| s[from..].iter().take_while(|c| unicode::decimal(**c).is_some()).count();
    let n = digits(i);
    if !(1..=2).contains(&n) || s.get(i + n) != Some(&':') {
        return None;
    }
    let value = |a: usize, b: usize| s[a..b].iter().fold(0i64, |v, c| v * 10 + unicode::decimal(*c).unwrap() as i64);
    let h = value(i, i + n);
    let j = i + n + 1;
    if digits(j) < 2 {
        return None;
    }
    let m = value(j, j + 2);
    if !s[j + 2..].iter().all(|c| unicode::space(*c)) {
        return None;
    }
    Some((h, m))
}

/// parse_at(text, now): the next time the clock says `text`, or None
pub fn parse_at(text: &Json, now: &DateTime) -> Result<Option<DateTime>> {
    if matches!(text, Json::Null) || matches!(text, Json::Str(s) if s.is_empty()) {
        return Ok(None);
    }
    let shown = text.to_str();
    let Some((h, m)) = hhmm(&shown).filter(|(h, m)| *h <= 23 && *m <= 59) else {
        return oncemore(
            "OncemoreError",
            format!("a start time is HH:MM (24-hour), not {}", text.repr()),
            vec![
                ("code", Json::str("start_at")),
                ("params", Json::Obj(vec![("at".into(), Json::Str(shown))])),
            ],
        );
    };
    let mut when = DateTime { hour: h, minute: m, second: 0, micro: 0, ..*now };
    if when <= *now {
        when = when.next_day()?;
    }
    Ok(Some(when))
}

/// pause(seconds, clock, sleep): sleep, ended (Cancelled) as soon as the
/// job is stopped
pub fn pause(seconds: f64, clock: &mut dyn FnMut() -> f64, sleep: &mut dyn FnMut(f64)) -> Result<()> {
    let end = clock() + seconds;
    loop {
        check_cancelled()?;
        let left = end - clock();
        if left <= 0.0 {
            return Ok(());
        }
        sleep(py::min2(TICK, left));
    }
}

/// wait_until(when, rep, clock, sleep): said as the step "wait", then the
/// wait. `timestamp` is when.timestamp() (the local zone's).
pub fn wait_until(
    when: Option<&DateTime>,
    step: &mut dyn FnMut(&str, &str, &str),
    timestamp: &dyn Fn(&DateTime) -> f64,
    clock: &mut dyn FnMut() -> f64,
    sleep: &mut dyn FnMut(f64),
) -> Result<()> {
    let Some(when) = when else {
        return Ok(());
    };
    let hhmm = format!("{:02}:{:02}", when.hour, when.minute);
    step("wait", &format!("Waiting until {hhmm}"), &hhmm);
    let left = timestamp(when) - clock();
    pause(py::max2(0.0, left), clock, sleep)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tomorrow_when_gone_by() {
        let now = DateTime { year: 2024, month: 2, day: 28, hour: 23, minute: 30, second: 0, micro: 0 };
        let w = parse_at(&Json::str(" 9:05 "), &now).unwrap().unwrap();
        assert_eq!(w.isoformat(), "2024-02-29T09:05:00");
        assert!(parse_at(&Json::str("24:00"), &now).is_err());
    }
}
