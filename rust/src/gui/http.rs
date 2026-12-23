//! HTTP as the Python server speaks it: http.server.BaseHTTPRequestHandler
//! with its default protocol, HTTP/1.0. One request a connection (the
//! Python server never keeps a connection open: its protocol is HTTP/1.0,
//! so neither `Connection: keep-alive` nor HTTP/1.1 does), the request line
//! and each header line at most 65,536 bytes, at most 100 header lines, and
//! the same answers to a request it cannot read: 414, 400, 505, 431 and 501
//! with Python's HTML page, `Connection: close` and its reason phrases.

use std::io::{BufRead, BufReader, Read, Write};
use std::net::TcpStream;

use super::sys;

/// The Python whose words the server answers in (ONCEMORE_RUST_AS_PYTHON,
/// "3.11", "3.12" or "3.13", the default): the reason phrases of 413, 414
/// and 422, json's error words and mimetypes' table differ between them.
#[derive(Clone, Copy, Debug)]
pub struct Py {
    pub minor: u32,
}

impl Py {
    pub fn from_env() -> Py {
        let minor = std::env::var("ONCEMORE_RUST_AS_PYTHON")
            .ok()
            .and_then(|v| v.strip_prefix("3.").and_then(|m| m.parse().ok()))
            .unwrap_or(13);
        Py { minor }
    }

    pub fn v313(&self) -> bool {
        self.minor >= 13
    }

    /// sum() of floats compensated (Python 3.12 and later)
    pub fn compensated(&self) -> bool {
        self.minor >= 12
    }

    /// BaseHTTPRequestHandler.responses[code]: (phrase, explanation)
    pub fn phrase(&self, code: u16) -> (&'static str, &'static str) {
        let new = self.minor >= 13;
        match code {
            100 => ("Continue", "Request received, please continue"),
            200 => ("OK", "Request fulfilled, document follows"),
            206 => ("Partial Content", "Partial content follows."),
            400 => ("Bad Request", "Bad request syntax or unsupported method"),
            401 => ("Unauthorized", "No permission -- see authorization schemes"),
            403 => ("Forbidden", "Request forbidden -- authorization will not help"),
            404 => ("Not Found", "Nothing matches the given URI"),
            405 => (
                "Method Not Allowed",
                "Specified method is invalid for this resource",
            ),
            409 => ("Conflict", "Request conflict"),
            413 if new => ("Content Too Large", "Content is too large"),
            413 => ("Request Entity Too Large", "Entity is too large"),
            414 if new => ("URI Too Long", "URI is too long"),
            414 => ("Request-URI Too Long", "URI is too long"),
            416 if new => ("Range Not Satisfiable", "Cannot satisfy request range"),
            416 => ("Requested Range Not Satisfiable", "Cannot satisfy request range"),
            422 if new => ("Unprocessable Content", ""),
            422 => ("Unprocessable Entity", ""),
            431 => (
                "Request Header Fields Too Large",
                "The server is unwilling to process the request because its header fields are too large",
            ),
            500 => ("Internal Server Error", "Server got itself in trouble"),
            501 => ("Not Implemented", "Server does not support this operation"),
            505 => ("HTTP Version Not Supported", "Cannot fulfill request"),
            _ => ("", ""),
        }
    }
}

/// The longest request line or header line read (http.client._MAXLINE)
pub const MAX_LINE: usize = 65536;
/// The most header lines read (http.client._MAXHEADERS)
pub const MAX_HEADERS: usize = 100;
/// How long a read may wait for the client (the Python server waits for
/// ever, a thread kept for each silent connection; DECISIONS §416)
pub const IDLE: std::time::Duration = std::time::Duration::from_secs(10);

/// A request as parse_request leaves it.
#[derive(Debug, Default)]
pub struct Request {
    pub command: String,
    /// the path as sent ("//x" made "/x", as Python does)
    pub path: String,
    pub version: String,
    /// (name, value) in order, both read as Latin-1
    pub headers: Vec<(String, String)>,
}

impl Request {
    /// headers.get(name): the first of that name, any case
    pub fn header(&self, name: &str) -> Option<&str> {
        self.headers
            .iter()
            .find(|(k, _)| k.eq_ignore_ascii_case(name))
            .map(|(_, v)| v.as_str())
    }
}

/// One connection: the request read from it and the answer written.
pub struct Conn {
    pub reader: BufReader<TcpStream>,
    pub stream: TcpStream,
    pub py: Py,
    pub server: String,
    /// self.request_version (HTTP/0.9: no status line, no headers)
    pub request_version: String,
    /// self.command (HEAD: no body)
    pub command: String,
    pub requestline: String,
    /// whether an answer was written
    pub answered: bool,
}

fn latin1(b: &[u8]) -> String {
    b.iter().map(|&c| c as char).collect()
}

/// str.split() of a Latin-1 text: Python's whitespace in that range
fn py_split(s: &str) -> Vec<&str> {
    s.split(|c: char| {
        matches!(
            c,
            '\t' | '\n' | '\x0b' | '\x0c' | '\r' | '\x1c'..='\x1f' | ' ' | '\u{85}' | '\u{a0}'
        )
    })
    .filter(|w| !w.is_empty())
    .collect()
}

fn escape(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

/// repr() of a str
fn repr(s: &str) -> String {
    crate::py::repr_str(s)
}

impl Conn {
    pub fn new(stream: TcpStream, py: Py, server: String) -> std::io::Result<Conn> {
        stream.set_read_timeout(Some(IDLE))?;
        Ok(Conn {
            reader: BufReader::new(stream.try_clone()?),
            stream,
            py,
            server,
            request_version: "HTTP/0.9".into(),
            command: String::new(),
            requestline: String::new(),
            answered: false,
        })
    }

    /// rfile.readline(limit)
    fn readline(&mut self, limit: usize) -> std::io::Result<Vec<u8>> {
        let mut out = vec![];
        loop {
            let buf = match self.reader.fill_buf() {
                Ok(b) => b,
                Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
                Err(e) => return Err(e),
            };
            if buf.is_empty() {
                return Ok(out);
            }
            let room = limit - out.len();
            let take = buf.iter().take(room).position(|&b| b == b'\n').map(|i| i + 1);
            let n = take.unwrap_or(buf.len().min(room));
            out.extend_from_slice(&buf[..n]);
            self.reader.consume(n);
            if take.is_some() || out.len() >= limit {
                return Ok(out);
            }
        }
    }

    /// rfile.read(n), reading until n bytes or the end
    pub fn read_body(&mut self, n: usize) -> std::io::Result<Vec<u8>> {
        let mut out = Vec::with_capacity(n.min(1 << 20));
        (&mut self.reader).take(n as u64).read_to_end(&mut out)?;
        Ok(out)
    }

    /// handle_one_request up to the method: the request, or None when it
    /// was answered already (or the connection gave nothing).
    pub fn read_request(&mut self) -> std::io::Result<Option<Request>> {
        let raw = self.readline(MAX_LINE + 1)?;
        if raw.len() > MAX_LINE {
            self.requestline.clear();
            self.request_version.clear();
            self.command.clear();
            self.send_error(414, None, None)?;
            return Ok(None);
        }
        if raw.is_empty() {
            return Ok(None);
        }
        self.parse_request(&raw)
    }

    fn parse_request(&mut self, raw: &[u8]) -> std::io::Result<Option<Request>> {
        self.command.clear();
        self.request_version = "HTTP/0.9".into();
        let line = latin1(raw);
        let line = line.trim_end_matches(['\r', '\n']).to_string();
        self.requestline = line.clone();
        let words = py_split(&line);
        if words.is_empty() {
            return Ok(None);
        }
        let mut version = "HTTP/0.9".to_string();
        if words.len() >= 3 {
            version = words[words.len() - 1].to_string();
            let number = version.strip_prefix("HTTP/").and_then(|b| {
                let parts: Vec<&str> = b.split('.').collect();
                // (str.isdigit: Unicode digits too, then int() of them)
                let ok = parts.len() == 2
                    && parts
                        .iter()
                        .all(|p| !p.is_empty() && p.chars().all(|c| crate::unicode::decimal(c).is_some()))
                    && parts.iter().all(|p| p.chars().count() <= 10);
                ok.then(|| (digits_value(parts[0]), digits_value(parts[1]), b.to_string()))
            });
            // (3.13 answers these errors with a status line and headers;
            // 3.11 and 3.12 keep HTTP/0.9 until the version is taken, so
            // they answer the page alone)
            let new = self.py.minor >= 13;
            let Some((major, _minor, base)) = number else {
                if new {
                    self.request_version.clear();
                }
                self.send_error(
                    400,
                    Some(&format!("Bad request version ({})", repr(&version))),
                    None,
                )?;
                return Ok(None);
            };
            if new {
                self.request_version = version.clone();
            }
            if major >= 2 {
                self.send_error(505, Some(&format!("Invalid HTTP version ({base})")), None)?;
                return Ok(None);
            }
            self.request_version = version.clone();
        }
        if !(2..=3).contains(&words.len()) {
            if self.py.minor >= 13 {
                self.request_version.clear();
            }
            self.send_error(400, Some(&format!("Bad request syntax ({})", repr(&line))), None)?;
            return Ok(None);
        }
        let (command, mut path) = (words[0].to_string(), words[1].to_string());
        let http09 = words.len() == 2;
        if http09 && command != "GET" {
            if self.py.minor >= 13 {
                self.request_version.clear();
            }
            self.send_error(
                400,
                Some(&format!("Bad HTTP/0.9 request type ({})", repr(&command))),
                None,
            )?;
            return Ok(None);
        }
        self.command = command.clone();
        if path.starts_with("//") {
            path = format!("/{}", path.trim_start_matches('/'));
        }
        let mut req = Request {
            command,
            path,
            version,
            headers: vec![],
        };
        if http09 && self.py.minor >= 13 {
            // (3.13 reads no headers after an HTTP/0.9 line; 3.11 and 3.12
            // read them as for any request)
            return Ok(Some(req));
        }
        // http.client.parse_headers: lines up to the empty one
        let mut lines: Vec<Vec<u8>> = vec![];
        loop {
            let l = self.readline(MAX_LINE + 1)?;
            if l.len() > MAX_LINE {
                self.send_error(
                    431,
                    Some("Line too long"),
                    Some(&format!(
                        "got more than {MAX_LINE} bytes when reading header line"
                    )),
                )?;
                return Ok(None);
            }
            let end = matches!(l.as_slice(), b"\r\n" | b"\n" | b"");
            lines.push(l);
            if lines.len() > MAX_HEADERS {
                self.send_error(
                    431,
                    Some("Too many headers"),
                    Some(&format!("got more than {MAX_HEADERS} headers")),
                )?;
                return Ok(None);
            }
            if end {
                break;
            }
        }
        req.headers = parse_header_lines(&lines);
        // (Expect: 100-continue is answered only by HTTP/1.1 servers)
        Ok(Some(req))
    }

    /// send_error(code, message, explain)
    pub fn send_error(
        &mut self,
        code: u16,
        message: Option<&str>,
        explain: Option<&str>,
    ) -> std::io::Result<()> {
        let (short, long) = self.py.phrase(code);
        let (short, long) = if short.is_empty() {
            ("???", "???")
        } else {
            (short, long)
        };
        let message = message.unwrap_or(short).to_string();
        let explain = explain.unwrap_or(long);
        self.log(&format!("code {code}, message {message}"));
        let mut head = self.status_line(code, Some(&message));
        self.header(&mut head, "Connection", "close");
        let body = format!(
            "<!DOCTYPE HTML>\n<html lang=\"en\">\n    <head>\n        <meta charset=\"utf-8\">\n        \
             <title>Error response</title>\n    </head>\n    <body>\n        <h1>Error response</h1>\n        \
             <p>Error code: {code}</p>\n        <p>Message: {}.</p>\n        <p>Error code explanation: {code} - {}.</p>\n    \
             </body>\n</html>\n",
            escape(&message),
            escape(explain)
        );
        self.header(&mut head, "Content-Type", "text/html;charset=utf-8");
        self.header(&mut head, "Content-Length", &body.len().to_string());
        self.end(&mut head);
        let mut out = head;
        if self.command != "HEAD" {
            out.extend_from_slice(body.as_bytes());
        }
        self.write(&out)
    }

    fn log(&self, message: &str) {
        if std::env::var("ONCEMORE_GUI_LOG").is_ok_and(|v| !v.is_empty()) {
            let peer = self
                .stream
                .peer_addr()
                .map(|a| a.ip().to_string())
                .unwrap_or_default();
            eprintln!("{peer} - - [{}] {message}", sys::http_date(sys::now()));
        }
    }

    /// send_response(code): the status line, Server and Date
    fn status_line(&self, code: u16, message: Option<&str>) -> Vec<u8> {
        self.log(&format!("\"{}\" {code} -", self.requestline));
        let mut out = vec![];
        if self.request_version != "HTTP/0.9" {
            let m = message.unwrap_or(self.py.phrase(code).0);
            out.extend(latin1_bytes(&format!("HTTP/1.0 {code} {m}\r\n")));
        }
        let mut out2 = out;
        self.header(&mut out2, "Server", &self.server);
        self.header(&mut out2, "Date", &sys::http_date(sys::now()));
        out2
    }

    fn header(&self, out: &mut Vec<u8>, k: &str, v: &str) {
        if self.request_version != "HTTP/0.9" {
            out.extend(latin1_bytes(&format!("{k}: {v}\r\n")));
        }
    }

    fn end(&self, out: &mut Vec<u8>) {
        if self.request_version != "HTTP/0.9" {
            out.extend_from_slice(b"\r\n");
        }
    }

    fn write(&mut self, data: &[u8]) -> std::io::Result<()> {
        self.answered = true;
        match self.stream.write_all(data).and_then(|_| self.stream.flush()) {
            Ok(()) => Ok(()),
            // (the page no longer wanted it, e.g. a timeline redrawn)
            Err(e)
                if matches!(
                    e.kind(),
                    std::io::ErrorKind::BrokenPipe | std::io::ErrorKind::ConnectionReset
                ) =>
            {
                Ok(())
            }
            Err(e) => Err(e),
        }
    }

    /// An answer: status, headers in order, the body (none for HEAD)
    pub fn respond(&mut self, code: u16, headers: &[(&str, String)], body: &[u8]) -> std::io::Result<()> {
        let mut head = self.status_line(code, None);
        for (k, v) in headers {
            self.header(&mut head, k, v);
        }
        self.end(&mut head);
        // (a large body follows the headers and is not copied behind them: §505)
        let first = if self.command == "HEAD" { 0 } else { body.len().min(1 << 16) };
        head.extend_from_slice(&body[..first]);
        self.write(&head)?;
        if first > 0 && first < body.len() {
            self.write(&body[first..])?;
        }
        Ok(())
    }

    /// The headers alone (a body written after them in pieces)
    pub fn respond_head(&mut self, code: u16, headers: &[(&str, String)]) -> std::io::Result<()> {
        let mut head = self.status_line(code, None);
        for (k, v) in headers {
            self.header(&mut head, k, v);
        }
        self.end(&mut head);
        self.write(&head)
    }

    pub fn write_more(&mut self, data: &[u8]) -> std::io::Result<()> {
        self.write(data)
    }

    /// The end of the connection (socketserver's shutdown_request): what
    /// the client still sends is read and dropped for a moment first, so a
    /// request body left unread does not reset the connection before the
    /// client reads the answer.
    pub fn finish(mut self) {
        let _ = self.stream.flush();
        let _ = self.stream.shutdown(std::net::Shutdown::Write);
        let _ = self
            .stream
            .set_read_timeout(Some(std::time::Duration::from_millis(200)));
        let mut sink = [0u8; 65536];
        let mut left: usize = 16 << 20;
        while left > 0 {
            match self.reader.read(&mut sink) {
                Ok(0) | Err(_) => break,
                Ok(n) => left = left.saturating_sub(n),
            }
        }
    }
}

fn digits_value(s: &str) -> u64 {
    s.chars()
        .filter_map(crate::unicode::decimal)
        .fold(0u64, |a, d| a.saturating_mul(10).saturating_add(u64::from(d)))
}

fn latin1_bytes(s: &str) -> Vec<u8> {
    s.chars()
        .map(|c| if (c as u32) < 256 { c as u8 } else { b'?' })
        .collect()
}

/// email.parser's reading of the header lines (compat32): "Name: value",
/// a line that starts with a space or a tab continuing the one before; the
/// first line that is not a header ends them.
fn parse_header_lines(lines: &[Vec<u8>]) -> Vec<(String, String)> {
    let mut out: Vec<(String, String)> = vec![];
    for (i, raw) in lines.iter().enumerate() {
        let line = latin1(raw);
        if matches!(line.as_str(), "\r\n" | "\n" | "") {
            break;
        }
        if line.starts_with([' ', '\t']) {
            if let Some(last) = out.last_mut() {
                last.1.push_str(&line);
            }
            continue;
        }
        if i == 0 && line.starts_with("From ") {
            continue;
        }
        let Some(colon) = line.find(':') else { break };
        let name = &line[..colon];
        if !name.chars().all(|c| ('\x21'..='\x7e').contains(&c) && c != ':') {
            break;
        }
        if colon == 0 {
            continue;
        }
        out.push((
            name.to_string(),
            line[colon + 1..].trim_start_matches([' ', '\t']).to_string(),
        ));
    }
    for h in &mut out {
        h.1 = h.1.trim_end_matches(['\r', '\n']).to_string();
    }
    out
}

/// urllib.parse.urlsplit(url)[2:4]: (path, query)
pub fn urlsplit(url: &str) -> (String, String) {
    // (leading C0 controls and spaces stripped, tabs and line ends removed)
    let url: String = url
        .trim_start_matches(|c: char| c <= ' ')
        .chars()
        .filter(|c| !matches!(c, '\t' | '\r' | '\n'))
        .collect();
    let mut rest = url.as_str();
    if let Some(i) = rest.find(':') {
        let scheme = &rest[..i];
        if i > 0
            && scheme.chars().next().is_some_and(|c| c.is_ascii_alphabetic())
            && scheme
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || matches!(c, '+' | '-' | '.'))
        {
            rest = &rest[i + 1..];
        }
    }
    if let Some(after) = rest.strip_prefix("//") {
        let end = after.find(['/', '?', '#']).unwrap_or(after.len());
        rest = &after[end..];
    }
    let rest = rest.split('#').next().unwrap_or("");
    match rest.split_once('?') {
        Some((p, q)) => (p.to_string(), q.to_string()),
        None => (rest.to_string(), String::new()),
    }
}

/// urllib.parse.unquote(s) (UTF-8, errors="replace")
pub fn unquote(s: &str) -> String {
    if !s.contains('%') {
        return s.to_string();
    }
    let chars: Vec<char> = s.chars().collect();
    let mut out = String::new();
    let mut bytes: Vec<u8> = vec![];
    let mut i = 0;
    let hex = |c: char| c.to_digit(16);
    while i < chars.len() {
        if chars[i] == '%' && i + 2 < chars.len() {
            if let (Some(a), Some(b)) = (hex(chars[i + 1]), hex(chars[i + 2])) {
                bytes.push((a * 16 + b) as u8);
                i += 3;
                continue;
            }
        }
        if !bytes.is_empty() {
            out.push_str(&String::from_utf8_lossy(&bytes));
            bytes.clear();
        }
        out.push(chars[i]);
        i += 1;
    }
    if !bytes.is_empty() {
        out.push_str(&String::from_utf8_lossy(&bytes));
    }
    out
}

/// dict(urllib.parse.parse_qsl(query)): the last value of each name; a
/// name without "=" or with an empty value is left out.
pub fn parse_qs_dict(query: &str) -> Vec<(String, String)> {
    let mut out: Vec<(String, String)> = vec![];
    for field in query.split('&') {
        if field.is_empty() {
            continue;
        }
        let Some((n, v)) = field.split_once('=') else {
            continue;
        };
        if v.is_empty() {
            continue;
        }
        let n = unquote(&n.replace('+', " "));
        let v = unquote(&v.replace('+', " "));
        match out.iter_mut().find(|(k, _)| *k == n) {
            Some(e) => e.1 = v,
            None => out.push((n, v)),
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn urls() {
        assert_eq!(
            urlsplit("/api/frame?path=a%20b&t=1#x"),
            ("/api/frame".into(), "path=a%20b&t=1".into())
        );
        assert_eq!(
            urlsplit("http://h:1/api/state?x"),
            ("/api/state".into(), "x".into())
        );
        assert_eq!(
            parse_qs_dict("a=1&b=&c&a=2&d=x+y%2B%e3%81%82%zz"),
            vec![("a".into(), "2".into()), ("d".into(), "x y+あ%zz".into())]
        );
        assert_eq!(unquote("%ff%41"), "\u{fffd}A");
    }

    #[test]
    fn headers() {
        let lines: Vec<Vec<u8>> = ["Host: a\r\n", "X-T:  b \r\n", " c\r\n", "\r\n"]
            .iter()
            .map(|s| s.as_bytes().to_vec())
            .collect();
        assert_eq!(
            parse_header_lines(&lines),
            vec![("Host".into(), "a".into()), ("X-T".into(), "b \r\n c".into())]
        );
    }
}
