//! update: Help > Check for Updates (DECISIONS §145) and the check at the
//! app's start (§372), ported in step 7b (§414). It is the one module of
//! the crate that reaches the network, and only through `Fetch`.
//!
//! Everything but the fetch itself is the Python's, byte for byte: which
//! addresses are allowed (urllib.parse.urlsplit's hostname), the request
//! (its address as urllib.request.Request holds it, User-agent and Accept,
//! the 20 s timeout), redirects followed as urllib's HTTPRedirectHandler
//! follows them and refused off GitHub's hosts, HTTP errors and a failed
//! connection as "cannot reach GitHub", the release read (json.load of the
//! reply's bytes), the version compared, the Mac's zip found, SHA256SUMS
//! read and the zip kept only when its SHA-256 matches, and the settings
//! of the check at start.
//!
//! The standard library has no TLS, so the fetch runs macOS's own
//! /usr/bin/curl (`Curl`): HTTPS only, HTTP/1.1 as urllib speaks it, no
//! redirect followed by curl, the request's own headers, no ~/.curlrc, the
//! timeout per connection and per stall as Python's socket timeout. The
//! parity drivers answer `Fetch` from the case instead and record each
//! request as the curl command it is (`curl_args`).

use crate::errors::{oncemore, raise, value_error, PyErr, Result};
use crate::json::{self, Json};
use crate::py::repr_str;
use crate::pyos;
use crate::pypath::{join, splitext};
use crate::sha256::Sha256;

pub const REPO: &str = "kajisho5/oncemore";
pub const API_URL: &str = "https://api.github.com/repos/kajisho5/oncemore/releases/latest";
pub const RELEASES_URL: &str = "https://github.com/kajisho5/oncemore/releases";
pub const HOSTS: [&str; 4] = [
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
];
pub const SCHEMES: [&str; 1] = ["https"];
pub const TIMEOUT: i64 = 20;
/// macOS's curl, on every Mac
pub const CURL: &str = "/usr/bin/curl";
/// The certificates the Python's TLS context adds on a Mac
pub const MAC_CERTS: &str = "/etc/ssl/cert.pem";
/// settings.UPDATE_EVERY: a check at start at most once a day
pub const UPDATE_EVERY: f64 = 24.0 * 3600.0;

/// oncemore.__version__, read from the package this crate is built beside
pub fn version() -> String {
    let src = include_str!("../../oncemore/__init__.py");
    for line in src.lines() {
        if let Some(rest) = line.strip_prefix("__version__ = \"") {
            return rest.trim_end_matches('"').to_string();
        }
    }
    String::new()
}

// -- version numbers --------------------------------------------------------------------

/// version_tuple(v): the first three runs of digits (\d: any script's), as
/// ints (their decimal text)
pub fn version_tuple(v: &str) -> Result<Vec<String>> {
    let mut runs: Vec<String> = vec![];
    let mut cur = String::new();
    for c in v.chars().chain(std::iter::once('\0')) {
        if crate::unicode::decimal(c).is_some() && c != '\0' {
            cur.push(c);
        } else if !cur.is_empty() {
            runs.push(std::mem::take(&mut cur));
        }
    }
    runs.into_iter()
        .take(3)
        .map(|r| crate::py::int_text(&r))
        .collect()
}

/// a > b of two version tuples
pub fn newer(a: &[String], b: &[String]) -> bool {
    for (x, y) in a.iter().zip(b) {
        match crate::py::cmp_int_texts(x, y) {
            std::cmp::Ordering::Equal => continue,
            o => return o == std::cmp::Ordering::Greater,
        }
    }
    a.len() > b.len()
}

// -- urllib.parse, as much as update uses ---------------------------------------------

const C0_OR_SPACE: &str = "\u{0}\u{1}\u{2}\u{3}\u{4}\u{5}\u{6}\u{7}\u{8}\t\n\u{b}\u{c}\r\u{e}\u{f}\u{10}\u{11}\u{12}\u{13}\u{14}\u{15}\u{16}\u{17}\u{18}\u{19}\u{1a}\u{1b}\u{1c}\u{1d}\u{1e}\u{1f} ";

/// urlsplit(url): (scheme, netloc, path, query, fragment)
#[derive(Clone, Debug, PartialEq)]
pub struct Split {
    pub scheme: String,
    pub netloc: String,
    pub path: String,
    pub query: String,
    pub fragment: String,
}

fn lower(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        crate::unicode::push_lower(c, &mut out);
    }
    out
}

fn is_ipv4(s: &str) -> bool {
    let parts: Vec<&str> = s.split('.').collect();
    parts.len() == 4
        && parts.iter().all(|p| {
            !p.is_empty()
                && p.len() <= 3
                && p.bytes().all(|b| b.is_ascii_digit())
                && !(p.len() > 1 && p.starts_with('0'))
                && p.parse::<u32>().is_ok_and(|v| v <= 255)
        })
}

fn is_ipv6(s: &str) -> bool {
    let s = match s.split_once('%') {
        Some((a, zone)) if !zone.is_empty() => a,
        Some(_) => return false,
        None => s,
    };
    let (body, v4) = match s.rfind(':') {
        Some(i) if s[i + 1..].contains('.') => {
            if !is_ipv4(&s[i + 1..]) {
                return false;
            }
            (&s[..i + 1], 2)
        }
        _ => (s, 0),
    };
    let body = if v4 == 2 && body.ends_with("::") {
        body
    } else if v4 == 2 {
        &body[..body.len() - 1]
    } else {
        body
    };
    let groups_ok = |g: &str| g.len() <= 4 && !g.is_empty() && g.bytes().all(|b| b.is_ascii_hexdigit());
    let count = |part: &str| -> Option<usize> {
        if part.is_empty() {
            return Some(0);
        }
        let gs: Vec<&str> = part.split(':').collect();
        gs.iter().all(|g| groups_ok(g)).then_some(gs.len())
    };
    match body.find("::") {
        Some(i) => {
            if body[i + 2..].contains("::") {
                return false;
            }
            match (count(&body[..i]), count(&body[i + 2..])) {
                (Some(a), Some(b)) => a + b + v4 <= 7,
                _ => false,
            }
        }
        None => count(body) == Some(8 - v4),
    }
}

fn bracketed_host(host: &str) -> Result<()> {
    if host.starts_with('v') || host.starts_with('V') {
        let rest = &host[1..];
        let ok = match rest.find('.') {
            Some(i) => {
                i > 0
                    && rest[..i].bytes().all(|b| b.is_ascii_hexdigit())
                    && !rest[i + 1..].is_empty()
                    && !rest[i + 1..].contains('\n')
            }
            None => false,
        };
        return if ok {
            Ok(())
        } else {
            value_error("IPvFuture address is invalid")
        };
    }
    if is_ipv4(host) {
        return value_error("An IPv4 address cannot be in brackets");
    }
    if is_ipv6(host) {
        return Ok(());
    }
    value_error(format!(
        "{} does not appear to be an IPv4 or IPv6 address",
        repr_str(host)
    ))
}

/// urllib.parse.urlsplit(url)
pub fn urlsplit(url: &str) -> Result<Split> {
    urlsplit_with(url, "")
}

fn urlsplit_with(url: &str, default_scheme: &str) -> Result<Split> {
    let mut url: String = url.trim_start_matches(|c| C0_OR_SPACE.contains(c)).to_string();
    url.retain(|c| c != '\t' && c != '\r' && c != '\n');
    let mut scheme: String = default_scheme
        .trim_matches(|c| C0_OR_SPACE.contains(c))
        .to_string();
    scheme.retain(|c| c != '\t' && c != '\r' && c != '\n');
    let (mut netloc, mut query, mut fragment) = (String::new(), String::new(), String::new());
    if let Some(i) = url.find(':') {
        let first = url.chars().next().unwrap();
        if i > 0
            && first.is_ascii_alphabetic()
            && url[..i]
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || "+-.".contains(c))
        {
            scheme = url[..i].to_ascii_lowercase();
            url = url[i + 1..].to_string();
        }
    }
    if url.starts_with("//") {
        let delim = ['/', '?', '#']
            .iter()
            .filter_map(|&c| url[2..].find(c).map(|k| k + 2))
            .min()
            .unwrap_or(url.len());
        netloc = url[2..delim].to_string();
        url = url[delim..].to_string();
        let (open, close) = (netloc.contains('['), netloc.contains(']'));
        if open != close {
            return value_error("Invalid IPv6 URL");
        }
        if open && close {
            let hp = netloc.rsplit_once('@').map_or(netloc.as_str(), |(_, h)| h);
            let host = match hp.split_once('[') {
                Some((before, bracketed)) => {
                    if !before.is_empty() {
                        return value_error("Invalid IPv6 URL");
                    }
                    let (h, port) = bracketed.split_once(']').unwrap_or((bracketed, ""));
                    if !port.is_empty() && !port.starts_with(':') {
                        return value_error("Invalid IPv6 URL");
                    }
                    h
                }
                None => hp.split_once(':').map_or(hp, |(h, _)| h),
            };
            bracketed_host(host)?;
        }
    }
    if let Some((a, b)) = url.split_once('#') {
        fragment = b.to_string();
        url = a.to_string();
    }
    if let Some((a, b)) = url.split_once('?') {
        query = b.to_string();
        url = a.to_string();
    }
    if !netloc.is_empty() && !netloc.is_ascii() {
        let n: String = netloc.chars().filter(|c| !"@:#?".contains(*c)).collect();
        let n2 = crate::codecs::nfkc(&n);
        if n != n2 && n2.chars().any(|c| "/?#@:".contains(c)) {
            return value_error(format!(
                "netloc '{netloc}' contains invalid characters under NFKC normalization"
            ));
        }
    }
    Ok(Split {
        scheme,
        netloc,
        path: url,
        query,
        fragment,
    })
}

impl Split {
    /// .hostname
    pub fn hostname(&self) -> Option<String> {
        let hostinfo = self
            .netloc
            .rsplit_once('@')
            .map_or(self.netloc.as_str(), |(_, h)| h);
        let host = match hostinfo.split_once('[') {
            Some((_, bracketed)) => bracketed.split_once(']').map_or(bracketed, |(h, _)| h),
            None => hostinfo.split_once(':').map_or(hostinfo, |(h, _)| h),
        };
        if host.is_empty() {
            return None;
        }
        Some(match host.split_once('%') {
            Some((h, zone)) => format!("{}%{zone}", lower(h)),
            None => lower(host),
        })
    }
}

fn uses_netloc(s: &str) -> bool {
    [
        "",
        "ftp",
        "http",
        "gopher",
        "nntp",
        "telnet",
        "imap",
        "wais",
        "file",
        "mms",
        "https",
        "shttp",
        "snews",
        "prospero",
        "rtsp",
        "rtsps",
        "rtspu",
        "rsync",
        "svn",
        "svn+ssh",
        "sftp",
        "nfs",
        "git",
        "git+ssh",
        "ws",
        "wss",
        "itms-services",
    ]
    .contains(&s)
}

fn uses_relative(s: &str) -> bool {
    [
        "", "ftp", "http", "gopher", "nntp", "imap", "wais", "file", "https", "shttp", "mms", "prospero",
        "rtsp", "rtsps", "rtspu", "sftp", "svn", "svn+ssh", "ws", "wss",
    ]
    .contains(&s)
}

fn uses_params(s: &str) -> bool {
    [
        "", "ftp", "hdl", "prospero", "http", "imap", "https", "shttp", "rtsp", "rtsps", "rtspu", "sip",
        "sips", "mms", "sftp", "tel",
    ]
    .contains(&s)
}

/// urlparse(url, scheme): (scheme, netloc, path, params, query, fragment)
fn urlparse(url: &str, default_scheme: &str) -> Result<[String; 6]> {
    let s = urlsplit_with(url, default_scheme)?;
    let (path, params) = if uses_params(&s.scheme) && s.path.contains(';') {
        // _splitparams
        let i = match s.path.rfind('/') {
            Some(slash) => s.path[slash..].find(';').map(|k| slash + k),
            None => s.path.find(';'),
        };
        match i {
            Some(i) => (s.path[..i].to_string(), s.path[i + 1..].to_string()),
            None => (s.path.clone(), String::new()),
        }
    } else {
        (s.path.clone(), String::new())
    };
    Ok([s.scheme, s.netloc, path, params, s.query, s.fragment])
}

/// urlunsplit (Python 3.13's)
fn urlunsplit(scheme: &str, netloc: &str, path: &str, query: &str, fragment: &str) -> String {
    let mut url = path.to_string();
    if !netloc.is_empty() {
        if !url.is_empty() && !url.starts_with('/') {
            url = format!("/{url}");
        }
        url = format!("//{netloc}{url}");
    } else if url.starts_with("//") {
        url = format!("//{url}");
    } else if !scheme.is_empty() && uses_netloc(scheme) && (url.is_empty() || url.starts_with('/')) {
        url = format!("//{url}");
    }
    if !scheme.is_empty() {
        url = format!("{scheme}:{url}");
    }
    if !query.is_empty() {
        url = format!("{url}?{query}");
    }
    if !fragment.is_empty() {
        url = format!("{url}#{fragment}");
    }
    url
}

fn urlunparse(p: &[String; 6]) -> String {
    let path = if p[3].is_empty() {
        p[2].clone()
    } else {
        format!("{};{}", p[2], p[3])
    };
    urlunsplit(&p[0], &p[1], &path, &p[4], &p[5])
}

/// urljoin(base, url)
pub fn urljoin(base: &str, url: &str) -> Result<String> {
    if base.is_empty() {
        return Ok(url.to_string());
    }
    if url.is_empty() {
        return Ok(base.to_string());
    }
    let b = urlparse(base, "")?;
    let mut u = urlparse(url, &b[0])?;
    if u[0] != b[0] || !uses_relative(&u[0]) {
        return Ok(url.to_string());
    }
    if uses_netloc(&u[0]) {
        if !u[1].is_empty() {
            return Ok(urlunparse(&u));
        }
        u[1] = b[1].clone();
    }
    if u[2].is_empty() && u[3].is_empty() {
        u[2] = b[2].clone();
        u[3] = b[3].clone();
        if u[4].is_empty() {
            u[4] = b[4].clone();
        }
        return Ok(urlunparse(&u));
    }
    let mut base_parts: Vec<String> = b[2].split('/').map(String::from).collect();
    if base_parts.last().is_some_and(|x| !x.is_empty()) {
        base_parts.pop();
    }
    let segments: Vec<String> = if u[2].starts_with('/') {
        u[2].split('/').map(String::from).collect()
    } else {
        let mut s = base_parts;
        s.extend(u[2].split('/').map(String::from));
        if s.len() > 2 {
            let last = s.pop().unwrap();
            let first = s.remove(0);
            let mut mid: Vec<String> = s.into_iter().filter(|x| !x.is_empty()).collect();
            mid.insert(0, first);
            mid.push(last);
            mid
        } else {
            s
        }
    };
    let mut resolved: Vec<String> = vec![];
    for seg in &segments {
        if seg == ".." {
            resolved.pop();
        } else if seg == "." {
            continue;
        } else {
            resolved.push(seg.clone());
        }
    }
    if segments.last().is_some_and(|s| s == "." || s == "..") {
        resolved.push(String::new());
    }
    let joined = resolved.join("/");
    u[2] = if joined.is_empty() { "/".into() } else { joined };
    Ok(urlunparse(&u))
}

/// quote(s, encoding="iso-8859-1", safe=string.punctuation)
fn quote_latin1(s: &str) -> Result<String> {
    let mut out = String::new();
    for (i, c) in s.chars().enumerate() {
        let u = c as u32;
        if c.is_ascii_alphanumeric() || (c.is_ascii_punctuation()) {
            out.push(c);
        } else if u <= 0xFF {
            out.push_str(&format!("%{u:02X}"));
        } else {
            return raise(
                "UnicodeEncodeError",
                format!("'latin-1' codec can't encode character '\\u{u:04x}' in position {i}: ordinal not in range(256)"),
            );
        }
    }
    Ok(out)
}

/// _allowed(url): HTTPS, to one of GitHub's hosts
pub fn allowed(url: &str) -> Result<bool> {
    let u = urlsplit(url)?;
    Ok(SCHEMES.contains(&u.scheme.as_str()) && HOSTS.contains(&u.hostname().unwrap_or_default().as_str()))
}

// -- the request and its reply ------------------------------------------------------------

/// urllib.request.Request as _open makes it: its full_url (unwrap()ped,
/// the fragment kept apart), its headers (as Request.add_header spells
/// them) and the timeout.
#[derive(Clone, Debug, PartialEq)]
pub struct Request {
    pub url: String,
    pub fragment: Option<String>,
    pub headers: Vec<(String, String)>,
    pub timeout: i64,
}

impl Request {
    pub fn new(url: &str, headers: Vec<(String, String)>) -> Request {
        let mut u = crate::unicode::strip(url).to_string();
        if u.starts_with('<') && u.ends_with('>') && !u.is_empty() {
            u = crate::unicode::strip(&u[1..u.len() - 1]).to_string();
        }
        if let Some(rest) = u.strip_prefix("URL:") {
            u = crate::unicode::strip(rest).to_string();
        }
        let (url, fragment) = match u.rsplit_once('#') {
            Some((a, b)) => (a.to_string(), Some(b.to_string())),
            None => (u, None),
        };
        Request {
            url,
            fragment,
            headers,
            timeout: TIMEOUT,
        }
    }

    /// .full_url
    pub fn full_url(&self) -> String {
        match &self.fragment {
            Some(f) if !f.is_empty() => format!("{}#{f}", self.url),
            _ => self.url.clone(),
        }
    }
}

/// /usr/bin/curl's arguments for the request: HTTPS only (a redirect is
/// not followed by curl but by `open`), HTTP/1.1 as urllib speaks it, the
/// address taken as written (no globbing, no dot segments squashed), the
/// headers urllib and http.client send (Accept only when the request has
/// one; Accept-Encoding: identity; Connection: close), urllib's 20 s as
/// the connection's timeout and as the longest stall, the reply's headers
/// before its body on standard output; ~/.curlrc not read; macOS's
/// certificates as the Python's TLS context loads them.
pub fn curl_args(req: &Request, mac_certs: bool) -> Vec<String> {
    let t = req.timeout.to_string();
    let mut a: Vec<String> = [
        CURL,
        "-q",
        "--silent",
        "--show-error",
        "--http1.1",
        "--proto",
        "=https",
        "--proto-redir",
        "=https",
        "--max-redirs",
        "0",
        "--globoff",
        "--path-as-is",
        "--connect-timeout",
        &t,
        "--speed-limit",
        "1",
        "--speed-time",
        &t,
        "--include",
        "--suppress-connect-headers",
    ]
    .iter()
    .map(|s| s.to_string())
    .collect();
    let mut has_accept = false;
    for (k, v) in &req.headers {
        has_accept |= k.eq_ignore_ascii_case("accept");
        a.push("--header".into());
        a.push(format!("{k}: {v}"));
    }
    if !has_accept {
        a.push("--header".into());
        a.push("Accept:".into());
    }
    for h in ["Accept-Encoding: identity", "Connection: close"] {
        a.push("--header".into());
        a.push(h.into());
    }
    if mac_certs {
        a.push("--cacert".into());
        a.push(MAC_CERTS.into());
    }
    a.push("--url".into());
    a.push(req.url.clone());
    a
}

/// A reply: its status, reason and headers, and its body as read.
pub trait Reply {
    fn status(&self) -> i64;
    fn reason(&self) -> String;
    /// The first header of that name (any case).
    fn header(&self, name: &str) -> Option<String>;
    /// read(n): up to n bytes, fewer only at the end
    fn read(&mut self, n: usize) -> Result<Vec<u8>>;
}

/// One request sent and its reply's head received (not following
/// redirects); Err(reason) when there is no reply (no connection, a
/// timeout: the URLError's reason).
pub trait Fetch {
    fn get(&self, req: &Request) -> std::result::Result<Box<dyn Reply>, String>;
}

/// The fetch by macOS's curl.
pub struct Curl;

struct CurlReply {
    status: i64,
    reason: String,
    headers: Vec<(String, String)>,
    body: Vec<u8>,
    child: crate::children::Kid,
    out: std::process::ChildStdout,
    done: bool,
}

impl Reply for CurlReply {
    fn status(&self) -> i64 {
        self.status
    }
    fn reason(&self) -> String {
        self.reason.clone()
    }
    fn header(&self, name: &str) -> Option<String> {
        self.headers
            .iter()
            .find(|(k, _)| k.eq_ignore_ascii_case(name))
            .map(|(_, v)| v.clone())
    }
    fn read(&mut self, n: usize) -> Result<Vec<u8>> {
        use std::io::Read;
        let mut buf = vec![0u8; 1 << 16];
        while self.body.len() < n && !self.done {
            match self.out.read(&mut buf) {
                Ok(0) => {
                    self.done = true;
                    let status = self.child.wait().map_err(|e| PyErr {
                        kind: "OSError".into(),
                        message: e.to_string(),
                    })?;
                    if !status.success() {
                        let mut err = String::new();
                        if let Some(mut e) = self.child.child.stderr.take() {
                            let _ = e.read_to_string(&mut err);
                        }
                        return raise("OSError", curl_reason(status.code(), &err));
                    }
                }
                Ok(k) => self.body.extend_from_slice(&buf[..k]),
                Err(e) => return raise("OSError", e.to_string()),
            }
        }
        let k = n.min(self.body.len());
        Ok(self.body.drain(..k).collect())
    }
}

impl Drop for CurlReply {
    fn drop(&mut self) {
        if !self.done {
            let _ = self.child.kill();
        }
        let _ = self.child.wait();
    }
}

/// The URLError's reason for curl's failure: "timed out" as a socket's
/// timeout says it, else curl's own words.
fn curl_reason(code: Option<i32>, stderr: &str) -> String {
    if code == Some(28) {
        return "timed out".into();
    }
    let line = stderr.lines().find(|l| !l.trim().is_empty()).unwrap_or("").trim();
    let line = match line.strip_prefix("curl: (") {
        Some(rest) => rest.split_once(") ").map_or(rest, |(_, m)| m),
        None => line,
    };
    if line.is_empty() {
        format!(
            "curl failed ({})",
            code.map_or("signal".into(), |c| c.to_string())
        )
    } else {
        line.to_string()
    }
}

impl Fetch for Curl {
    fn get(&self, req: &Request) -> std::result::Result<Box<dyn Reply>, String> {
        use std::io::Read;
        let mac = cfg!(target_os = "macos") && pyos::isfile(MAC_CERTS);
        let args = curl_args(req, mac);
        let mut c = std::process::Command::new(&args[0]);
        c.args(&args[1..])
            .stdin(std::process::Stdio::null())
            .stdout(std::process::Stdio::piped())
            .stderr(std::process::Stdio::piped());
        let mut child = crate::children::spawn(&mut c).map_err(|e| e.to_string())?;
        let mut out = child.child.stdout.take().unwrap();
        let mut data: Vec<u8> = vec![];
        let mut buf = [0u8; 4096];
        loop {
            // a head: up to its blank line; an interim 1xx head is passed over
            if let Some(end) = data.windows(4).position(|w| w == b"\r\n\r\n").map(|p| p + 4) {
                // (as http.client reads a head: ISO-8859-1)
                let head: String = data[..end].iter().map(|&b| b as char).collect();
                let rest = data[end..].to_vec();
                let mut lines = head.split("\r\n");
                let status_line = lines.next().unwrap_or("");
                let mut it = status_line.splitn(3, ' ');
                let _ = it.next();
                let status: i64 = it.next().and_then(|s| s.parse().ok()).unwrap_or(0);
                let reason = it.next().unwrap_or("").trim().to_string();
                if (100..200).contains(&status) {
                    data = rest;
                    continue;
                }
                let headers = lines
                    .filter_map(|l| {
                        l.split_once(':')
                            .map(|(k, v)| (k.trim().to_string(), v.trim().to_string()))
                    })
                    .collect();
                return Ok(Box::new(CurlReply {
                    status,
                    reason,
                    headers,
                    body: rest,
                    child,
                    out,
                    done: false,
                }));
            }
            match out.read(&mut buf) {
                Ok(0) => break,
                Ok(k) => data.extend_from_slice(&buf[..k]),
                Err(e) => return Err(e.to_string()),
            }
        }
        let status = child.wait().map_err(|e| e.to_string())?;
        let mut err = String::new();
        if let Some(mut e) = child.child.stderr.take() {
            let _ = e.read_to_string(&mut err);
        }
        Err(curl_reason(status.code(), &err))
    }
}

/// HTTPError's reason, and so the "cannot reach GitHub" details
fn cannot_reach<T>(reason: &str) -> Result<T> {
    oncemore(
        "OncemoreError",
        "cannot reach GitHub",
        vec![
            (
                "hint",
                Json::Str(format!(
                    "Check the internet connection, or open {RELEASES_URL} in a browser."
                )),
            ),
            ("details", Json::Obj(vec![("reason".into(), Json::str(reason))])),
        ],
    )
}

/// _open(url, accept): the reply to an allowed address, redirects followed
/// as urllib follows them (only to allowed addresses)
pub fn open(fetch: &dyn Fetch, url: &str, accept: Option<&str>) -> Result<Box<dyn Reply>> {
    if !allowed(url)? {
        return oncemore("OncemoreError", format!("not a GitHub address: {url}"), vec![]);
    }
    let mut headers = vec![("User-agent".to_string(), format!("oncemore/{}", version()))];
    if let Some(a) = accept.filter(|a| !a.is_empty()) {
        headers.push(("Accept".into(), a.to_string()));
    }
    let mut req = Request::new(url, headers);
    let mut visited: Option<Vec<(String, i64)>> = None;
    loop {
        let reply = match fetch.get(&req) {
            Ok(r) => r,
            Err(reason) => return cannot_reach(&reason),
        };
        let code = reply.status();
        if (200..300).contains(&code) {
            return Ok(reply);
        }
        let msg = reply.reason();
        let location = if [301, 302, 303, 307, 308].contains(&code) {
            reply.header("location").or_else(|| reply.header("uri"))
        } else {
            None
        };
        let Some(location) = location else {
            return cannot_reach(&msg);
        };
        let mut parts = urlparse(&location, "")?;
        if !["http", "https", "ftp", ""].contains(&parts[0].as_str()) {
            return cannot_reach(&format!("{msg} - Redirection to url '{location}' is not allowed"));
        }
        if parts[2].is_empty() && !parts[1].is_empty() {
            parts[2] = "/".into();
        }
        let newurl = urljoin(&req.full_url(), &quote_latin1(&urlunparse(&parts))?)?;
        if !allowed(&newurl)? {
            let host = urlsplit(&newurl)?.hostname().unwrap_or_else(|| "None".into());
            return oncemore("OncemoreError", format!("refused a redirect to {host}"), vec![]);
        }
        let new = Request::new(&newurl.replace(' ', "%20"), req.headers.clone());
        let mut seen = match visited.take() {
            Some(v) => {
                let n = v.iter().find(|(k, _)| *k == newurl).map_or(0, |x| x.1);
                if n >= 4 || v.len() >= 10 {
                    return cannot_reach(&format!(
                        "The HTTP server returned a redirect error that would lead to an infinite loop.\nThe last 30x error message was:\n{msg}"
                    ));
                }
                v
            }
            None => vec![],
        };
        match seen.iter_mut().find(|(k, _)| *k == newurl) {
            Some(item) => item.1 += 1,
            None => seen.push((newurl.clone(), 1)),
        }
        visited = Some(seen);
        req = new;
    }
}

/// read() of the whole body
fn read_all(r: &mut dyn Reply) -> Result<Vec<u8>> {
    let mut out = vec![];
    loop {
        let chunk = r.read(1 << 16)?;
        if chunk.is_empty() {
            return Ok(out);
        }
        out.extend(chunk);
    }
}

/// json.loads of a reply's bytes (its encoding found as json finds it)
pub fn json_of_bytes(b: &[u8], v313: bool) -> Result<Json> {
    let text = if b.starts_with(b"\xff\xfe") || b.starts_with(b"\xfe\xff") {
        if b.starts_with(b"\xff\xfe\x00\x00") {
            return raise("NotPorted", "UTF-32 replies are not read by the port");
        }
        crate::codecs::utf16_bom(b)?
    } else if b.starts_with(b"\x00\x00\xfe\xff") {
        return raise("NotPorted", "UTF-32 replies are not read by the port");
    } else if let Some(rest) = b.strip_prefix(b"\xef\xbb\xbf") {
        crate::zip::utf8(rest)?
    } else if (b.len() >= 4 && (b[0] == 0 || b[1] == 0)) || (b.len() == 2 && (b[0] == 0 || b[1] == 0)) {
        return raise(
            "NotPorted",
            "UTF-16 and UTF-32 replies without a byte order mark are not read by the port",
        );
    } else {
        crate::zip::utf8(b)?
    };
    match crate::pyjson::loads(&text, v313)? {
        Ok(v) => Ok(v),
        Err(f) => match f.located(&text) {
            Ok((msg, line, col)) => {
                let pos = match f {
                    crate::pyjson::Fail::Decode(_, p) => p,
                    _ => 0,
                };
                raise(
                    "JSONDecodeError",
                    format!("{msg}: line {line} column {col} (char {pos})"),
                )
            }
            Err(m) => value_error(m),
        },
    }
}

// -- check and download ---------------------------------------------------------------

/// mac_kind(machine): the word in the Mac app's zip name; None off a Mac
/// (`machine` None: this computer's)
pub fn mac_kind(machine: Option<&str>) -> Option<&'static str> {
    if !cfg!(target_os = "macos") && machine.is_none() {
        return None;
    }
    let m = match machine.filter(|m| !m.is_empty()) {
        Some(m) => lower(m),
        // (platform.machine(): arm64 on a Mac with Apple silicon, aarch64 on Linux)
        None => match std::env::consts::ARCH {
            "aarch64" if cfg!(target_os = "macos") => "arm64".into(),
            a => a.to_string(),
        },
    };
    match m.as_str() {
        "arm64" | "aarch64" => Some("AppleSilicon"),
        "x86_64" => Some("Intel"),
        _ => None,
    }
}

fn get(v: &Json, key: &str) -> Result<Json> {
    crate::usertemplates::get_or(v, key, Json::Null)
}

fn item(v: &Json, key: &str) -> Result<Json> {
    match v {
        Json::Obj(_) => v.get(key).cloned().ok_or_else(|| PyErr {
            kind: "KeyError".into(),
            message: repr_str(key),
        }),
        Json::Null => raise("TypeError", "'NoneType' object is not subscriptable"),
        Json::Arr(_) => raise("TypeError", "list indices must be integers or slices, not str"),
        Json::Str(_) => raise("TypeError", "string indices must be integers, not 'str'"),
        other => raise(
            "TypeError",
            format!("'{}' object is not subscriptable", other.class()),
        ),
    }
}

fn asset_for(assets: &[Json], version: &str, kind: &str) -> Result<Option<Json>> {
    let cpu = if kind == "AppleSilicon" { "arm64" } else { "x86_64" };
    for name in [
        format!("Oncemore-{version}-{kind}.zip"),
        format!("Oncemore-{version}-{cpu}.zip"),
    ] {
        for a in assets {
            if get(a, "name")?.as_str() == Some(name.as_str()) {
                return Ok(Some(a.clone()));
            }
        }
    }
    Ok(None)
}

/// check(machine): {"current", "latest", "newer", "notes", "url", "asset"}
pub fn check(fetch: &dyn Fetch, machine: Option<&str>, v313: bool) -> Result<Json> {
    let mut r = open(fetch, API_URL, Some("application/vnd.github+json"))?;
    let rel = json_of_bytes(&read_all(r.as_mut())?, v313)?;
    drop(r);
    let tag = crate::usertemplates::or(&get(&rel, "tag_name")?, Json::str(""));
    let latest = match &tag {
        Json::Str(s) => s.trim_start_matches('v').to_string(),
        other => return crate::usertemplates::no_attr(other, "lstrip"),
    };
    if latest.is_empty() {
        return oncemore("OncemoreError", "GitHub gave no release", vec![]);
    }
    let kind = mac_kind(machine);
    let assets = crate::usertemplates::iterate(&crate::usertemplates::or(
        &get(&rel, "assets")?,
        Json::Arr(vec![]),
    ))?;
    let asset = match kind {
        Some(k) => asset_for(&assets, &latest, k)?,
        None => None,
    };
    let mut sums = None;
    for a in &assets {
        if get(a, "name")?.as_str() == Some("SHA256SUMS") {
            sums = Some(a.clone());
            break;
        }
    }
    let current = version();
    let newer = newer(&version_tuple(&latest)?, &version_tuple(&current)?);
    let notes = crate::usertemplates::or(&get(&rel, "body")?, Json::str(""));
    let url = crate::usertemplates::or(&get(&rel, "html_url")?, Json::str(RELEASES_URL));
    let asset = match asset.filter(Json::truthy) {
        Some(a) => Json::Obj(vec![
            ("name".into(), item(&a, "name")?),
            ("size".into(), get(&a, "size")?),
            ("url".into(), item(&a, "browser_download_url")?),
            (
                "sums".into(),
                match sums {
                    Some(s) if s.truthy() => item(&s, "browser_download_url")?,
                    Some(s) => s,
                    None => Json::Null,
                },
            ),
        ]),
        None => Json::Null,
    };
    Ok(Json::Obj(vec![
        ("current".into(), Json::Str(current)),
        ("latest".into(), Json::Str(latest)),
        ("newer".into(), Json::Bool(newer)),
        ("notes".into(), notes),
        ("url".into(), url),
        ("asset".into(), asset),
    ]))
}

/// downloads_dir(): ~/Downloads, else ~
pub fn downloads_dir(home: &str) -> String {
    let d = join(home, "Downloads");
    if pyos::isdir(&d) {
        d
    } else {
        home.to_string()
    }
}

fn url_of(v: &Json) -> Result<String> {
    match v {
        Json::Str(s) => Ok(s.clone()),
        other => raise(
            "NotPorted",
            format!("an address that is not a str ({})", other.class()),
        ),
    }
}

/// str.split() (on any whitespace)
fn words(s: &str) -> Vec<&str> {
    s.split(crate::unicode::space).filter(|w| !w.is_empty()).collect()
}

/// int(x) of the reply's Content-Length or the asset's size
fn int_of(v: &Json) -> Result<i64> {
    match v {
        Json::Str(s) => match crate::py::int_of(s)? {
            Json::Int(i) => Ok(i),
            _ => raise("NotPorted", "a size past 64 bits"),
        },
        Json::Int(i) => Ok(*i),
        Json::Bool(b) => Ok(*b as i64),
        Json::Float(x) if x.is_finite() => Ok(x.trunc() as i64),
        Json::Float(x) if x.is_nan() => value_error("cannot convert float NaN to integer"),
        Json::Float(_) => raise("OverflowError", "cannot convert float infinity to integer"),
        other => raise(
            "TypeError",
            format!(
                "int() argument must be a string, a bytes-like object or a real number, not '{}'",
                other.class()
            ),
        ),
    }
}

/// download(asset, folder, progress): the zip fetched into the folder,
/// kept only when its SHA-256 is SHA256SUMS's; its path
pub fn download(
    fetch: &dyn Fetch,
    asset: &Json,
    folder: Option<&str>,
    home: &str,
    progress: &mut dyn FnMut(i64, i64),
) -> Result<String> {
    let sums_url = get(asset, "sums")?;
    if !sums_url.truthy() {
        return oncemore(
            "OncemoreError",
            "the release lists no SHA256SUMS: not downloaded",
            vec![],
        );
    }
    let mut r = open(fetch, &url_of(&sums_url)?, None)?;
    let raw = r.read(1 << 20)?;
    drop(r);
    let sums = String::from_utf8_lossy(&raw).into_owned();
    let mut want: Option<String> = None;
    for line in crate::chapterfile::splitlines(&sums) {
        let w = words(&line);
        if w.len() == 2 {
            let name = item(asset, "name")?;
            if name.as_str() == Some(w[1].trim_start_matches('*')) {
                want = Some(lower(w[0]));
                break;
            }
        }
    }
    let ok = want.as_ref().is_some_and(|w| {
        w.len() == 64
            && w.bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
    });
    let name = || -> Result<String> { Ok(item(asset, "name")?.to_str()) };
    if !ok {
        return oncemore(
            "OncemoreError",
            format!("SHA256SUMS has no line for {}: not downloaded", name()?),
            vec![],
        );
    }
    let want = want.unwrap();
    let folder = match folder.filter(|f| !f.is_empty()) {
        Some(f) => f.to_string(),
        None => downloads_dir(home),
    };
    let mut dest = crate::usertemplates::join_any(&folder, &item(asset, "name")?)?;
    let (base, ext) = splitext(&dest);
    let mut n = 2;
    while pyos::exists(&dest) {
        dest = format!("{base}-{n}{ext}");
        n += 1;
    }
    let part = format!("{dest}.part");
    let fetched = (|| -> Result<()> {
        let mut r = open(fetch, &url_of(&item(asset, "url")?)?, None)?;
        let mut f = std::fs::File::create(&part).map_err(|e| crate::pypath::os_error(&e, &part))?;
        let length = r.header("Content-Length").map(Json::Str).unwrap_or(Json::Null);
        let total = int_of(&crate::usertemplates::or(
            &length,
            crate::usertemplates::or(&get(asset, "size")?, Json::Int(0)),
        ))?;
        let mut h = Sha256::new();
        let mut got = 0i64;
        loop {
            let chunk = r.read(1 << 16)?;
            if chunk.is_empty() {
                break;
            }
            use std::io::Write;
            f.write_all(&chunk)
                .map_err(|e| crate::pypath::os_error(&e, &part))?;
            h.update(&chunk);
            got += chunk.len() as i64;
            progress(got, total);
        }
        drop(f);
        drop(r);
        if h.hex() != want {
            return oncemore(
                "OncemoreError",
                format!("{} does not match its SHA-256: not kept", name()?),
                vec![(
                    "hint",
                    Json::str("Try again, or download it from the releases page."),
                )],
            );
        }
        pyos::replace(&part, &dest)
    })();
    if pyos::exists(&part) {
        pyos::remove(&part)?;
    }
    fetched?;
    Ok(dest)
}

// -- the check at start's settings (settings.py, §372) -------------------------------

/// update_at_start_env(): ONCEMORE_UPDATE_AT_START's 1 or 0
pub fn at_start_env(raw: Option<&str>) -> Option<bool> {
    match crate::unicode::strip(raw.unwrap_or("")) {
        "1" => Some(true),
        "0" => Some(false),
        _ => None,
    }
}

/// update_at_start(): the environment's answer, else the settings' (data:
/// settings.load())
pub fn at_start(data: &Json, env: Option<&str>) -> Option<bool> {
    if let Some(v) = at_start_env(env) {
        return Some(v);
    }
    match data.get("update_at_start") {
        Some(Json::Bool(b)) => Some(*b),
        _ => None,
    }
}

/// set_update_at_start(on): the settings to save
pub fn set_at_start(data: &Json, on: &Json) -> Result<Json> {
    let Json::Bool(_) = on else {
        return value_error("update_at_start must be true or false");
    };
    let mut d = match data {
        Json::Obj(items) => items.clone(),
        _ => vec![],
    };
    json::set(&mut d, "update_at_start", on.clone());
    Ok(Json::Obj(d))
}

/// update_last_check(): the time of the last check at start
pub fn last_check(data: &Json) -> Result<Option<f64>> {
    Ok(match data.get("update_last_check") {
        Some(Json::Int(i)) => Some(*i as f64),
        Some(Json::Big(_)) => return raise("OverflowError", "int too large to convert to float"),
        Some(Json::Float(x)) if x.is_finite() => Some(*x),
        _ => None,
    })
}

/// update_check_due(now)
pub fn check_due(data: &Json, env: Option<&str>, now: f64) -> Result<bool> {
    if at_start(data, env) != Some(true) {
        return Ok(false);
    }
    Ok(match last_check(data)? {
        None => true,
        Some(last) => !(0.0 <= now - last && now - last < UPDATE_EVERY),
    })
}

/// note_update_check(now): the settings to save
pub fn note_check(data: &Json, now: f64) -> Json {
    let mut d = match data {
        Json::Obj(items) => items.clone(),
        _ => vec![],
    };
    json::set(&mut d, "update_last_check", Json::Float(now));
    Json::Obj(d)
}

/// \d+(\.\d+){0,2}, whole (any script's digits)
fn version_text(v: &str) -> bool {
    let parts: Vec<&str> = v.split('.').collect();
    parts.len() <= 3
        && parts
            .iter()
            .all(|p| !p.is_empty() && p.chars().all(|c| crate::unicode::decimal(c).is_some()))
}

/// update_skipped(): the version the person chose to skip
pub fn skipped(data: &Json) -> Option<String> {
    match data.get("update_skip") {
        Some(Json::Str(s)) if version_text(s) => Some(s.clone()),
        _ => None,
    }
}

/// set_update_skipped(version): the settings to save
pub fn set_skipped(data: &Json, version: &Json) -> Result<Json> {
    let mut d = match data {
        Json::Obj(items) => items.clone(),
        _ => vec![],
    };
    match version {
        Json::Null => d.retain(|(k, _)| k != "update_skip"),
        Json::Str(s) if version_text(s) => json::set(&mut d, "update_skip", version.clone()),
        _ => return value_error("skip takes a version such as 1.7.0"),
    }
    Ok(Json::Obj(d))
}

/// The app's check at start (server.api_post_update_start_check): why it
/// is not made ("off", "launch", "day"), or None and the settings to save
/// (the time noted)
pub fn start_check(
    data: &Json,
    env: Option<&str>,
    done: bool,
    now: f64,
) -> Result<(Option<&'static str>, Option<Json>)> {
    if at_start(data, env) != Some(true) {
        return Ok((Some("off"), None));
    }
    if done {
        return Ok((Some("launch"), None));
    }
    if !check_due(data, env, now)? {
        return Ok((Some("day"), None));
    }
    Ok((None, Some(note_check(data, now))))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn versions() {
        assert_eq!(version_tuple("v1.6.26-rc1").unwrap(), vec!["1", "6", "26"]);
        assert!(newer(
            &version_tuple("1.10").unwrap(),
            &version_tuple("1.9.9").unwrap()
        ));
        assert!(!newer(
            &version_tuple("1.6").unwrap(),
            &version_tuple("1.6.0").unwrap()
        ));
        assert!(!version().is_empty());
    }

    #[test]
    fn addresses() {
        assert!(allowed("https://api.github.com/x").unwrap());
        assert!(allowed("HTTPS://GitHub.com:443/x").unwrap());
        assert!(!allowed("http://github.com/x").unwrap());
        assert!(!allowed("https://github.com.evil/x").unwrap());
        assert!(!allowed("https://github.com@evil.com/").unwrap());
        assert!(allowed("https://evil.com@github.com/").unwrap());
        assert_eq!(urljoin("https://a.b/c/d?q#f", "../e").unwrap(), "https://a.b/e");
        assert_eq!(urljoin("https://a.b/c/d", "//x.y/z").unwrap(), "https://x.y/z");
    }

    #[test]
    fn the_curl_command() {
        let req = Request::new(API_URL, vec![("User-agent".into(), "oncemore/1".into())]);
        let a = curl_args(&req, true);
        assert_eq!(a[0], "/usr/bin/curl");
        assert_eq!(a[1], "-q");
        assert!(a.windows(2).any(|w| w[0] == "--proto" && w[1] == "=https"));
        assert!(a.windows(2).any(|w| w[0] == "--header" && w[1] == "Accept:"));
        assert_eq!(a[a.len() - 2..], ["--url".to_string(), API_URL.to_string()]);
        assert!(!a.iter().any(|x| x == "-L" || x == "--location"));
    }
}
