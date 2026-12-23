//! batch: one DVD image per session (DECISIONS §140; step 7b, §414). The
//! sessions' CSV read, the template filled for each row, every row checked
//! before anything is built, each image built (the build's, through
//! `Host`), read back and verified, and the manifest written.

use crate::build::{self, Built};
use crate::discimage::{self, Udf};
use crate::errors::{oncemore, raise, PyErr, Result};
use crate::json::{self, Json};
use crate::model::Project;
use crate::py::repr_str;
use crate::pyos;
use crate::pypath::{abspath, basename, join, open_rb, read_at};
use crate::sha256::Sha256;

pub const SECTOR: i64 = 2048;
pub const MANIFEST: &str = "manifest.json";

fn err<T>(message: String) -> Result<T> {
    oncemore("OncemoreError", message, vec![])
}

fn hinted<T>(message: String, hint: &str) -> Result<T> {
    oncemore("OncemoreError", message, vec![("hint", Json::str(hint))])
}

/// A ProjectError with its issues
pub fn project_error(message: String, issues: Vec<Json>) -> PyErr {
    let extra = Json::Obj(vec![("issues".into(), Json::Arr(issues))]);
    PyErr {
        kind: "ProjectError".into(),
        message: format!("{message}\0\0{}", json::dumps(&extra)),
    }
}

/// An OncemoreError's message and the issues it carries (either way the
/// crate words them: "\0\0" + JSON, or splitdisc's "\0" + JSON)
pub fn parts(e: &PyErr) -> (String, Vec<Json>) {
    let (m, x) = match e.message.split_once("\0\0") {
        Some((m, x)) => (m, x),
        None => match e.message.split_once('\0') {
            Some((m, x)) => (m, x),
            None => (e.message.as_str(), ""),
        },
    };
    let x = json::parse(x).unwrap_or(Json::Null);
    (
        m.to_string(),
        x.get("issues")
            .and_then(Json::as_arr)
            .cloned()
            .unwrap_or_default(),
    )
}

pub fn is_oncemore(kind: &str) -> bool {
    matches!(
        kind,
        "OncemoreError" | "ProjectError" | "MissingToolsError" | "ToolFailedError" | "DiscFaultsError" | "Cancelled"
    )
}

/// One row: its columns' values, in the header's order.
pub type Row = Vec<(String, String)>;

/// read_sessions(path): (columns, rows)
pub fn read_sessions(path: &str) -> Result<(Vec<String>, Vec<Row>)> {
    let raw = match std::fs::read(path) {
        Ok(r) => r,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return err(format!("{path}: file not found")),
        Err(e) => return Err(crate::pypath::os_error(&e, path)),
    };
    let body = raw.strip_prefix(b"\xef\xbb\xbf").unwrap_or(&raw);
    let Ok(text) = std::str::from_utf8(body) else {
        return hinted(format!("{path}: not UTF-8 text"), "Save the CSV as UTF-8.");
    };
    let mut lines = vec![];
    let failed = crate::namelist::csv_lines(text, ',', &mut lines).err();
    let mut it = lines.into_iter();
    let header: Option<Vec<String>> = it.next().map(|(r, _)| r);
    let columns: Vec<String> = header
        .clone()
        .unwrap_or_default()
        .iter()
        .map(|c| crate::unicode::strip(c).to_string())
        .collect();
    let mut rows = vec![];
    for (row, line) in it {
        if row.is_empty() {
            continue;
        }
        let names = header.clone().unwrap_or_default();
        // dict(zip(fieldnames, row)), restkey None for a long row, None for
        // the missing values of a short one
        let mut d: Vec<(Option<String>, Option<String>)> = vec![];
        let put =
            |d: &mut Vec<(Option<String>, Option<String>)>, k: Option<String>, v: Option<String>| match d
                .iter_mut()
                .find(|(x, _)| *x == k)
            {
                Some(item) => item.1 = v,
                None => d.push((k, v)),
            };
        for (k, v) in names.iter().zip(&row) {
            put(&mut d, Some(k.clone()), Some(v.clone()));
        }
        if names.len() < row.len() {
            put(&mut d, None, None);
        } else {
            for k in &names[row.len()..] {
                put(&mut d, Some(k.clone()), None);
            }
        }
        if d.iter().any(|(k, _)| k.is_none()) {
            return err(format!("{path}: line {line} has more fields than the header"));
        }
        if !d
            .iter()
            .any(|(_, v)| !crate::unicode::strip(v.as_deref().unwrap_or("")).is_empty())
        {
            continue;
        }
        let mut out: Row = vec![];
        for (k, v) in d {
            let k = crate::unicode::strip(&k.unwrap()).to_string();
            let v = crate::unicode::strip(v.as_deref().unwrap_or("")).to_string();
            match out.iter_mut().find(|(x, _)| *x == k) {
                Some(item) => item.1 = v,
                None => out.push((k, v)),
            }
        }
        rows.push(out);
    }
    if let Some(e) = failed {
        return raise("Error", e);
    }
    if !columns.iter().any(|c| c == "name") {
        return hinted(
            format!("{path}: no `name` column"),
            "The header row names the columns; `name` is each image's file name (<name>.iso).",
        );
    }
    if rows.is_empty() {
        return err(format!("{path}: no sessions (only a header row)"));
    }
    Ok((columns, rows))
}

/// _PLACEHOLDER's next match in `s` from `from`: (start, end, column)
fn placeholder(s: &[char], from: usize) -> Option<(usize, usize, String)> {
    let space = |c: char| crate::unicode::space(c);
    let brace = |c: char| c == '{' || c == '}';
    let mut i = from;
    while i + 1 < s.len() {
        if s[i] == '{' && s[i + 1] == '{' {
            let j = i + 2;
            let mut ws = 0;
            while j + ws < s.len() && space(s[j + ws]) {
                ws += 1;
            }
            for lead in (0..=ws).rev() {
                let g0 = j + lead;
                let mut e = g0;
                while e < s.len() && !brace(s[e]) {
                    e += 1;
                    // the rest: \s* then }}
                    let mut r = e;
                    while r < s.len() && space(s[r]) {
                        r += 1;
                    }
                    if r + 1 < s.len() && s[r] == '}' && s[r + 1] == '}' {
                        return Some((i, r + 2, s[g0..e].iter().collect()));
                    }
                }
            }
        }
        i += 1;
    }
    None
}

/// fill(value, row): (the value with each {{column}} replaced, the columns
/// it names that the row has not, sorted)
pub fn fill(value: &Json, row: &Row) -> (Json, Vec<String>) {
    let mut missing: Vec<String> = vec![];
    let mut text = |s: &str| -> String {
        let c: Vec<char> = s.chars().collect();
        let mut out = String::new();
        let mut at = 0;
        while let Some((a, b, col)) = placeholder(&c, at) {
            out.extend(&c[at..a]);
            match row.iter().find(|(k, _)| *k == col) {
                Some((_, v)) => out.push_str(v),
                None => {
                    if !missing.contains(&col) {
                        missing.push(col);
                    }
                    out.extend(&c[a..b]);
                }
            }
            at = b;
        }
        out.extend(&c[at..]);
        out
    };
    fn walk(v: &Json, f: &mut dyn FnMut(&str) -> String) -> Json {
        match v {
            Json::Str(s) => Json::Str(f(s)),
            Json::Arr(xs) => Json::Arr(xs.iter().map(|x| walk(x, f)).collect()),
            Json::Obj(items) => Json::Obj(items.iter().map(|(k, x)| (k.clone(), walk(x, f))).collect()),
            other => other.clone(),
        }
    }
    let filled = walk(value, &mut text);
    missing.sort();
    (filled, missing)
}

/// [A-Za-z0-9][A-Za-z0-9._-]{0,99}, whole
fn name_ok(s: &str) -> bool {
    let b = s.as_bytes();
    !b.is_empty()
        && b.len() <= 100
        && s.is_ascii()
        && b[0].is_ascii_alphanumeric()
        && b[1..]
            .iter()
            .all(|&c| c.is_ascii_alphanumeric() || c == b'.' || c == b'_' || c == b'-')
}

/// build.inspect(project, prepare=False): the media probed (the caller's)
pub trait Inspect {
    fn inspect(&self, project: &Project) -> Result<()>;
}

/// What plan needs: the project schema, the computer (build_project's
/// Host), the inspection, and which Python's json words a refusal.
pub struct Plan<'a> {
    pub schema: &'a Json,
    pub host: &'a dyn build::Host,
    pub inspect: &'a dyn Inspect,
    pub v313: bool,
}

fn get(row: &Row, key: &str) -> String {
    row.iter()
        .find(|(k, _)| k == key)
        .map(|(_, v)| v.clone())
        .unwrap_or_default()
}

fn built(p: &Plan, data: &Json, path: &str, check: bool) -> Result<Box<Project>> {
    match build::build_project(data, path, check, false, None, p.schema, p.host)? {
        Built::Project(b) => Ok(b),
        Built::Invalid { message, issues, .. } => Err(project_error(message, issues)),
    }
}

/// plan(template, sessions, check_files): [(row number, row, project)]
pub fn plan(
    p: &Plan,
    template: &str,
    sessions: &str,
    check_files: bool,
) -> Result<Vec<(i64, Row, Box<Project>)>> {
    let path = crate::project::resolve_project_path(template);
    let data = match crate::project::read_json(&path, p.v313)? {
        Ok(d) => d,
        Err(refused) => {
            let g = |k: &str| refused.get(k).cloned().unwrap_or(Json::Null);
            return oncemore(
                "ProjectError",
                g("error").to_str(),
                vec![
                    ("issues", g("issues")),
                    ("code", g("code")),
                    ("params", g("params")),
                ],
            );
        }
    };
    if !matches!(data, Json::Obj(_)) {
        return Err(project_error(
            format!("{path}: a project file is a JSON object"),
            vec![],
        ));
    }
    let fmt = match data.get("disc") {
        Some(d @ Json::Obj(_)) => d.get("format").cloned().unwrap_or(Json::str("dvd")),
        _ => Json::str("dvd"),
    };
    if !matches!(&fmt, Json::Null) && fmt.as_str() != Some("dvd") {
        return hinted(
            format!(
                "{path}: batch writes DVD images; this project is {}",
                fmt.to_str()
            ),
            "Use a DVD project (disc.format \"dvd\") as the template.",
        );
    }
    let (_, rows) = read_sessions(sessions)?;
    let mut out = vec![];
    let mut issues: Vec<Json> = vec![];
    let mut names: Vec<(String, i64)> = vec![];
    let issue = |path: String, message: String| {
        Json::Obj(vec![
            ("path".into(), Json::Str(path)),
            ("message".into(), Json::Str(message)),
        ])
    };
    for (i, row) in rows.into_iter().enumerate() {
        let n = i as i64 + 1;
        let name = get(&row, "name");
        let where_ = format!("row {n} ({})", if name.is_empty() { "no name" } else { &name });
        let lower = name.to_ascii_lowercase();
        if name.chars().count() > 100 {
            let head: String = name.chars().take(20).collect();
            issues.push(issue(
                format!("row {n} ({head}...).name"),
                format!("the name is too long ({} letters; at most 100)", name.chars().count()),
            ));
        } else if !name_ok(&name) {
            issues.push(issue(
                format!("{where_}.name"),
                "a file name of letters, digits, '.', '_' and '-' (not starting with '.' or '-')".into(),
            ));
        } else if let Some((_, k)) = names.iter().find(|(x, _)| *x == lower) {
            issues.push(issue(format!("{where_}.name"), format!("the same as row {k}")));
        } else {
            names.push((lower, n));
        }
        let (filled, missing) = fill(&data, &row);
        if !missing.is_empty() {
            let cols: Vec<String> = missing.iter().map(|c| format!("{{{{{c}}}}}")).collect();
            issues.push(issue(
                where_.clone(),
                format!("the template uses {}: no such column", cols.join(", ")),
            ));
            continue;
        }
        let r = (|| -> Result<Box<Project>> {
            let project = built(p, &filled, &path, check_files)?;
            if check_files {
                p.inspect.inspect(&*built(p, &filled, &path, true)?)?;
            }
            Ok(project)
        })();
        match r {
            Ok(project) => out.push((n, row, project)),
            Err(e) if e.kind == "ProjectError" => {
                let (message, found) = parts(&e);
                if found.is_empty() {
                    issues.push(issue(where_, message));
                } else {
                    for x in found {
                        issues.push(issue(
                            format!(
                                "{where_}: {}",
                                x.get("path").map(Json::to_str).unwrap_or_default()
                            ),
                            x.get("message").map(Json::to_str).unwrap_or_default(),
                        ));
                    }
                }
            }
            Err(e) if is_oncemore(&e.kind) => issues.push(issue(where_, parts(&e).0)),
            Err(e) => return Err(e),
        }
    }
    if !issues.is_empty() {
        return Err(project_error(
            format!("{sessions}: {} problem(s) in the sessions", issues.len()),
            issues,
        ));
    }
    Ok(out)
}

/// _sha256_file(path)
pub fn sha256_file(path: &str) -> Result<String> {
    crate::sha256::file_hex(path).map_err(|e| crate::pypath::os_error(&e, path))
}

/// verify(image, disc_dir, label, name): {"files", "video_ts_bytes"}
pub fn verify(udf: &dyn Udf, image: &str, disc_dir: &str, label: &str, name: Option<&str>) -> Result<Json> {
    let names = discimage::volume_names(udf, image)?;
    let field = |k: &str| -> Result<Json> {
        match &names {
            Json::Obj(_) => names.get(k).cloned().ok_or_else(|| PyErr {
                kind: "KeyError".into(),
                message: repr_str(k),
            }),
            other => raise(
                "TypeError",
                format!("'{}' object is not subscriptable", other.class()),
            ),
        }
    };
    let udf_volume = field("udf_volume")?;
    if udf_volume.as_str() != Some(label) {
        return err(format!(
            "{image}: volume name {}, not {}",
            udf_volume.repr(),
            repr_str(label)
        ));
    }
    if let Some(name) = name.filter(|n| !n.is_empty()) {
        let logical = field("udf_logical")?;
        if logical.as_str() != Some(name) {
            return err(format!(
                "{image}: logical volume name {}, not {}",
                logical.repr(),
                repr_str(name)
            ));
        }
    }
    if pyos::getsize(image)? % SECTOR != 0 {
        return err(format!("{image}: not a whole number of 2048-byte sectors"));
    }
    let src = join(disc_dir, "VIDEO_TS");
    let want = pyos::listdir(&src)?;
    let mut f = open_rb(image)?;
    let found = crate::layerbreak::iso9660_files(&mut f, "VIDEO_TS")?;
    let mut keys: Vec<String> = found.iter().map(|(k, _)| k.clone()).collect();
    keys.sort();
    let upper: Vec<String> = want
        .iter()
        .map(|w| {
            let mut u = String::new();
            for c in w.chars() {
                crate::unicode::push_upper(c, &mut u);
            }
            u
        })
        .collect();
    if keys != upper {
        return err(format!(
            "{image}: VIDEO_TS holds {}, not {}",
            keys.join(", "),
            want.join(", ")
        ));
    }
    let mut total = 0;
    for (name, up) in want.iter().zip(&upper) {
        let (sector, size) = found.iter().find(|(k, _)| k == up).unwrap().1;
        let path = join(&src, name);
        let authored = pyos::getsize(&path)?;
        if size != authored {
            return err(format!(
                "{image}: VIDEO_TS/{name} is {size} bytes in the image, {authored} authored"
            ));
        }
        let mut h = Sha256::new();
        let mut left = size;
        let mut at = (sector * SECTOR) as u64;
        while left > 0 {
            let block = read_at(&mut f, at, left.min(1 << 20) as u64)?;
            if block.is_empty() {
                return err(format!("{image}: VIDEO_TS/{name} runs past the image's end"));
            }
            h.update(&block);
            at += block.len() as u64;
            left -= block.len() as i64;
        }
        if h.hex() != sha256_file(&path)? {
            return err(format!("{image}: VIDEO_TS/{name} differs from the authored file"));
        }
        total += size;
    }
    Ok(Json::Obj(vec![
        ("files".into(), Json::Int(want.len() as i64)),
        ("video_ts_bytes".into(), Json::Int(total)),
    ]))
}

/// _write_manifest(path, manifest): through path.tmp
pub fn write_manifest(path: &str, manifest: &Json) -> Result<()> {
    let tmp = format!("{path}.tmp");
    let mut text = String::new();
    crate::presets::indented(manifest, 0, &mut text);
    text.push('\n');
    pyos::write(&tmp, text.as_bytes())?;
    pyos::replace(&tmp, path)
}

/// What run asks of the build and the reporter: build.build_iso (its
/// result, {"warnings"...}), build._remove_on_failure, reporter.step, and
/// the time now (datetime.now(utc) without microseconds, isoformat).
pub trait Host {
    fn build_iso(
        &self,
        project: &Project,
        image: &str,
        build_dir: &str,
        fast: bool,
        cache: bool,
    ) -> Result<Json>;
    fn remove_on_failure(&self, build_dir: &str, e: PyErr) -> PyErr;
    fn step(&self, step: &str, message: &str, item: &str);
    fn now(&self) -> String;
}

/// run(template, sessions, out_dir, reporter, fast, cache):
/// {"manifest", "images", "warnings"}
pub fn run(
    p: &Plan,
    udf: &dyn Udf,
    host: &dyn Host,
    template: &str,
    sessions: &str,
    out_dir: &str,
    fast: bool,
    cache: bool,
) -> Result<Json> {
    let jobs = plan(p, template, sessions, true)?;
    crate::writes::output(out_dir, "folder", None, &[], "")?;
    let out_dir = abspath(out_dir);
    pyos::makedirs(&out_dir, true)?;
    let manifest_path = join(&out_dir, MANIFEST);
    let mut images: Vec<Json> = vec![];
    let head = vec![
        ("oncemore".to_string(), Json::Str(crate::update::version())),
        ("created".to_string(), Json::Str(host.now())),
        (
            "template".to_string(),
            Json::Str(crate::project::resolve_project_path(template)),
        ),
        ("sessions".to_string(), Json::Str(abspath(sessions))),
    ];
    let manifest = |images: &Vec<Json>| {
        let mut m = head.clone();
        m.push(("images".into(), Json::Arr(images.clone())));
        Json::Obj(m)
    };
    write_manifest(&manifest_path, &manifest(&images))?;
    let mut warnings = vec![];
    let count = jobs.len();
    for (k, (n, row, project)) in jobs.into_iter().enumerate() {
        let name = get(&row, "name");
        host.step("batch", &format!("Session {} of {count}: {name}", k + 1), &name);
        let image = join(&out_dir, &format!("{name}.iso"));
        let build_dir = join(&out_dir, &format!(".{name}.oncemore-build"));
        let r = (|| -> Result<(Json, Json)> {
            let res = host.build_iso(&project, &image, &build_dir, fast, cache)?;
            host.step("verify", &format!("Verifying {name}.iso"), &name);
            let checked = verify(
                udf,
                &image,
                &join(&build_dir, "disc"),
                &project.disc.label,
                project.disc.name.as_deref(),
            )?;
            Ok((res, checked))
        })();
        let (res, checked) = match r {
            Ok(x) => x,
            Err(e) => {
                return Err(host.remove_on_failure(&build_dir, e));
            }
        };
        pyos::rmtree(&build_dir);
        if let Some(Json::Arr(ws)) = res.get("warnings") {
            for w in ws {
                warnings.push(Json::Str(format!("{name}: {}", w.to_str())));
            }
        }
        images.push(Json::Obj(vec![
            ("row".into(), Json::Int(n)),
            ("name".into(), Json::Str(name.clone())),
            ("image".into(), Json::Str(basename(&image))),
            ("label".into(), Json::Str(project.disc.label.clone())),
            ("bytes".into(), Json::Int(pyos::getsize(&image)?)),
            ("sha256".into(), Json::Str(sha256_file(&image)?)),
            ("titles".into(), Json::Int(project.titles.len() as i64)),
            ("verified".into(), checked),
        ]));
        write_manifest(&manifest_path, &manifest(&images))?;
    }
    Ok(Json::Obj(vec![
        ("manifest".into(), Json::Str(manifest_path)),
        ("images".into(), Json::Arr(images)),
        ("warnings".into(), Json::Arr(warnings)),
    ]))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn placeholders() {
        let row: Row = vec![("name".into(), "A".into()), (" ".into(), "S".into())];
        let (v, m) = fill(&Json::str("x{{ name }}y{{nope}}{{   }}{{}}{{{name}}"), &row);
        assert_eq!(v, Json::str("xAy{{nope}}S{{}}{A"));
        assert_eq!(m, vec!["nope".to_string()]);
    }
}
