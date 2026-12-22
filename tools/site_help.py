"""The site's help pages, made from the app's own manual (DECISIONS §443).

    python tools/site_help.py build <site folder>     write the pages there
    python tools/site_help.py check <new tag> [<old tag>]
                                                      refuse a release whose
                                                      app changed and whose
                                                      manuals did not

`build` writes help/index.html and ja/help/index.html from
oncemore/gui/static/manual-<language>.md, and updates/ and ja/updates/ from
docs/release-notes/v*.md (English, a line "---", Japanese). .github/workflows/pages.yml runs it at every
publication, so the pages are never written by hand and never kept in the
repository. `check` is run by .github/workflows/release.yml.
"""

import glob
import html
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://kajisho5.github.io/oncemore/"
REPO = "https://github.com/kajisho5/oncemore"
STATIC = "oncemore/gui/static/"
MANUALS = (STATIC + "manual-en.md", STATIC + "manual-ja.md")
# what a user sees or sets: a release that changes one of these changes the manual
SEEN = (STATIC + "app.js", "oncemore/project.schema.json", "oncemore/cli.py")
NO_CHANGE = re.compile(r"<!-- help: no change needed: \S.*-->")

T = {
    "en": {"title": "Help", "search": "Search the help", "none": "Nothing found.",
           "lead": "The same text as in the app (Help menu, or F1). It is for version {v}.",
           "ref": "The app's Help shows every command of its menu bar here.",
           "other": "日本語", "home": "Home", "download": "Download",
           "updates": "What's new", "versions": "Versions",
           "updates_lead": "What each version added and fixed. In the app, Help > Check for Updates "
                           "downloads a new version (from 1.5.0 on); your projects stay as they are.",
           "desc": "How to use oncemore: menus, chapters, burning, questions and answers."},
    "ja": {"title": "ヘルプ", "search": "ヘルプを検索", "none": "見つかりませんでした。",
           "lead": "アプリの中のヘルプ（ヘルプメニュー、または F1）と同じ内容です。バージョン {v} のものです。",
           "ref": "アプリのヘルプでは、ここにメニューバーのすべてのコマンドが並びます。",
           "other": "English", "home": "トップ", "download": "ダウンロード",
           "updates": "更新内容", "versions": "バージョン",
           "updates_lead": "バージョンごとの追加と修正です。アプリでは「ヘルプ › アップデートを確認…」で"
                           "新しいバージョンをダウンロードできます（1.5.0 から）。プロジェクトはそのまま使えます。",
           "desc": "oncemore の使い方。メニュー、チャプター、書き込み、よくある質問。"},
}


def read(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


def version():
    return re.search(r'^__version__ = "(.*)"', read("oncemore", "__init__.py"), re.M)[1]


def inline(text):
    """`code`, **bold**, *italic* and [links](…), as the app's helpInline."""
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for p in parts:
        if len(p) > 2 and p[0] == p[-1] == "`":
            out.append(f"<code>{html.escape(p[1:-1])}</code>")
            continue
        p = html.escape(p)
        p = re.sub(r"\[([^\]]+)\]\((#[\w-]+|https://[^)\s]+)\)", r'<a href="\2">\1</a>', p)
        out.append(p)
    s = "".join(out)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return re.sub(r"(^|[^A-Za-z0-9_*>])\*([^*\s][^*]*)\*", r"\1<i>\2</i>", s)


def blocks(md, reference=""):
    """[(level, id, title, html)]: a section for each heading, the text up to
    the next one; the Markdown the app's helpSections reads, and "-" bullets
    (the release notes)."""
    out, block = [], None

    def flush():
        nonlocal block
        if block and out:
            kind, items = block
            if kind in ("ul", "ol"):
                body = "".join(f"<li>{inline(' '.join(x))}</li>" for x in items)
                out[-1][3].append(f"<{kind}>{body}</{kind}>")
            else:
                css = ' class="help-note"' if kind == "note" else ""
                out[-1][3].append(f"<p{css}>{inline(' '.join(items))}</p>")
        block = None

    for raw in md.split("\n"):
        line = raw.rstrip()
        h = re.match(r"(#{1,3}) (.*?)(?: \{#([\w-]+)\})?$", line)
        li = re.match(r"(\*|-|\d+\.) (.*)$", line)
        note = re.match(r"> (.*)$", line)
        if h:
            flush()
            out.append((len(h[1]), h[3] or "", h[2], []))
        elif line == "<!-- menu-reference -->":
            flush()
            out[-1][3].append(f"<p>{html.escape(reference)}</p>")
        elif re.match(r"<!--.*-->$", line):
            flush()
        elif li:
            kind = "ul" if li[1] in "*-" else "ol"
            if not block or block[0] != kind:
                flush()
                block = (kind, [])
            block[1].append([li[2]])
        elif not line:
            flush()
        elif block and block[0] in ("ul", "ol") and raw[:1].isspace():
            block[1][-1].append(line.strip())
        else:
            kind = "note" if note else "p"
            if not block or block[0] != kind:
                flush()
                block = (kind, [])
            block[1].append(note[1] if note else line.strip())
    flush()
    return [(a, b, c, "\n".join(d)) for a, b, c, d in out]


SEARCH = """<script>
// the search hides the sections without the words; every word must be there
const q = document.getElementById("q"), none = document.getElementById("none");
const secs = [...document.querySelectorAll(".help-text section")].map((s) => [s, s.textContent.toLowerCase()]);
q.addEventListener("input", () => {
  const words = q.value.toLowerCase().split(/\\s+/).filter(Boolean);
  let n = 0;
  for (const [s, text] of secs) { s.hidden = !words.every((w) => text.includes(w)); n += !s.hidden; }
  none.hidden = n > 0;
});
addEventListener("hashchange", () => { if (q.value) { q.value = ""; q.dispatchEvent(new Event("input")); document.querySelector(location.hash)?.scrollIntoView(); } });
</script>"""


def page(lang, path, title, desc, main, up, other, script=""):
    """One page; `path` under the site, `up` the way back to its root."""
    t = T[lang]
    home = up if lang == "en" else up + "ja/"
    en, ja = (path, other) if lang == "en" else (other, path)
    alt = (f'<link rel="alternate" hreflang="en" href="{URL}{en}">\n'
           f'<link rel="alternate" hreflang="ja" href="{URL}{ja}">\n')
    links = [(home, t["home"]), (home + "help/", t["title"]), (home + "updates/", t["updates"]),
             (REPO + "/releases/latest", t["download"])]
    nav = "\n    ".join(f'<a href="{a}">{b}</a>' for a, b in links)
    code = "ja" if lang == "en" else "en"
    nav += f'\n    <a href="{up}{other}" hreflang="{code}" lang="{code}">{t["other"]}</a>'
    image = "social-preview-ja.png" if lang == "ja" else "social-preview.png"
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} — oncemore</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{URL}{path}">
{alt}<meta property="og:type" content="website">
<meta property="og:title" content="{html.escape(title)} — oncemore">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:url" content="{URL}{path}">
<meta property="og:image" content="{URL}images/{image}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{up}images/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{up}style.css">
</head>
<body>
<header class="wrap top">
  <a class="logo" href="{home}"><img src="{up}images/logo/lockup-dark.svg" alt="oncemore" width="190" height="40"></a>
  <nav>
    {nav}
  </nav>
</header>
<main class="wrap help">
{main}
</main>
{script}
</body>
</html>
"""


def help_page(lang):
    t = T[lang]
    secs = blocks(read(STATIC, f"manual-{lang}.md"), t["ref"])
    toc, body, is_open = [], [], False
    for level, ident, title, text in secs:
        if level == 1:
            continue
        if level == 2:
            if is_open:
                body.append("</section>")
            is_open = True
            body.append(f'<section id="{ident}"><h2>{inline(title)}</h2>\n{text}')
            toc.append(f'<li><a href="#{ident}">{inline(title)}</a></li>')
        else:
            body.append(f'<h3 id="{ident}">{inline(title)}</h3>\n{text}' if ident
                        else f"<h3>{inline(title)}</h3>\n{text}")
    if is_open:
        body.append("</section>")
    main = (f'<h1>{t["title"]}</h1>\n<p class="intro">{t["lead"].format(v=version())}</p>\n'
            f'<div class="help-cols">\n<nav class="help-toc" aria-label="{t["title"]}">\n'
            f'<input id="q" type="search" placeholder="{t["search"]}" aria-label="{t["search"]}">\n'
            f'<ul>{"".join(toc)}</ul>\n</nav>\n<div class="help-text">\n'
            f'<p id="none" hidden>{t["none"]}</p>\n' + "\n".join(body) + "\n</div>\n</div>")
    up, path, other = ("../", "help/", "ja/help/") if lang == "en" else ("../../", "ja/help/", "help/")
    return page(lang, path, t["title"], t["desc"], main, up, other, SEARCH)


def notes(lang):
    """[(version, Markdown)], the newest first: that language's half of each
    version's release notes."""
    found = []
    for path in glob.glob(os.path.join(ROOT, "docs", "release-notes", "v*.md")):
        v = os.path.basename(path)[1:-3]
        if not re.fullmatch(r"\d+\.\d+\.\d+", v):
            continue
        with open(path, encoding="utf-8") as f:
            halves = f.read().split("\n---\n")
        found.append((tuple(int(x) for x in v.split(".")), v, halves[-1 if lang == "ja" else 0]))
    return [(v, text) for _, v, text in sorted(found, reverse=True)]


def updates_page(lang):
    t = T[lang]
    body, toc = [], []
    for v, text in notes(lang):
        ident = "v" + v.replace(".", "-")
        toc.append(f'<li><a href="#{ident}">{v}</a></li>')
        # (without the first line, which says the version again, the quote
        # that is the same in each, and how to install)
        text = "\n".join(x for x in text.split("\n")
                         if not x.startswith(("> ", "**oncemore ")))
        parts = [f'<section id="{ident}"><h2>{v}</h2>']
        for _, _, title, inner in blocks("# .\n" + text):
            if title in ("Install", "インストール"):
                break
            parts.append((f"<h3>{inline(title)}</h3>\n" if title != "." else "") + inner)
        body.append("\n".join(parts) + "\n</section>")
    main = (f'<h1>{t["updates"]}</h1>\n<p class="intro">{html.escape(t["updates_lead"])}</p>\n'
            f'<div class="help-cols">\n<nav class="help-toc" aria-label="{t["versions"]}">'
            f'<ul>{"".join(toc)}</ul></nav>\n'
            '<div class="help-text">\n' + "\n".join(body) + "\n</div>\n</div>")
    up, path, other = (("../", "updates/", "ja/updates/") if lang == "en"
                       else ("../../", "ja/updates/", "updates/"))
    return page(lang, path, t["updates"], t["updates_lead"], main, up, other)


def build(site):
    for path, text in (("help", help_page("en")), ("ja/help", help_page("ja")),
                       ("updates", updates_page("en")), ("ja/updates", updates_page("ja"))):
        folder = os.path.join(site, *path.split("/"))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as f:
            f.write(text)


def problems(changed, text):
    """Why a release that changed the files `changed`, with the notes `text`,
    cannot go out: [message]."""
    seen = [x for x in SEEN if x in changed]
    missing = [x for x in MANUALS if x not in changed]
    if not seen or not missing or NO_CHANGE.search(text):
        return []
    return [f"{', '.join(seen)} changed since the last release, but not {', '.join(missing)}. "
            "Describe the change in both manuals, or say why it needs no words: a line "
            "<!-- help: no change needed: <why> --> in the release notes."]


def check(tag, old=None):
    def git(*args):
        return subprocess.run(["git", "-C", ROOT, *args], check=True, text=True,
                              capture_output=True).stdout
    if old is None:
        key = lambda t: tuple(int(x) for x in t[1:].split("."))      # noqa: E731
        tags = [t for t in git("tag").split() if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
        before = [t for t in tags if key(t) < key(tag)]
        if not before:
            sys.exit(f"no release before {tag} among the tags: fetch them (git fetch --tags)")
        old = max(before, key=key)
    path = os.path.join(ROOT, "docs", "release-notes", tag + ".md")
    if not os.path.exists(path):
        sys.exit(f"docs/release-notes/{tag}.md is missing")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    bad = problems(set(git("diff", "--name-only", old, "HEAD").split("\n")), text)
    if bad:
        sys.exit("\n".join(bad))
    print(f"help: in step since {old}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "build":
        build(sys.argv[2])
    elif len(sys.argv) in (3, 4) and sys.argv[1] == "check":
        check(*sys.argv[2:])
    else:
        sys.exit(__doc__)
