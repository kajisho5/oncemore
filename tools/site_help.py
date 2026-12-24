"""The site as it is published: the pages of site/, and the help made from the app's own manual (DECISIONS §443),
once for people and once for an AI (§560).

    python tools/site_help.py build <folder> [<release.json>]
                                                      put the site together there
    python tools/site_help.py check <new tag> [<old tag>]
                                                      refuse a release whose
                                                      app changed and whose
                                                      manuals did not

`build` writes help/index.html and ja/help/index.html from
oncemore/gui/static/manual-<language>.md, and updates/ and ja/updates/ from
docs/release-notes/v*.md (English, a line "---", Japanese). For an AI that is asked how something is done
it writes the manual once more as ai/ and ja/ai/: a page of contents and a short page for each heading, the
whole manual as one text file, and llms.txt. .github/workflows/pages.yml runs it at every publication, so the
pages are never written by hand and never kept in the repository. release.json, GitHub's answer about the
latest release, puts that version and its two files for the Mac on the home pages; without it their buttons
lead to the page of the latest release. `check` is run by .github/workflows/release.yml.
"""

import glob
import hashlib
import html
import json
import os
import re
import shutil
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
           "other": "日本語", "home": "Home", "download": "Download", "issues": "Report a problem",
           "updates": "What’s new", "versions": "Versions",
           "updates_lead": "What each version added and fixed. In the app, Help > Check for Updates "
                           "downloads a new version (from 1.5.0 on); your projects stay as they are.",
           "desc": "How to use oncemore: menus, chapters, burning, questions and answers.",
           "copy": "Copy this section for an AI", "copied": "Copied", "from": "From the manual of oncemore {v}, “{title}” ({url}):",
           "version": "The current version is {v}. "},
    "ja": {"title": "ヘルプ", "search": "ヘルプを検索", "none": "見つかりませんでした。",
           "lead": "アプリの中のヘルプ（ヘルプメニュー、または F1）と同じ内容です。バージョン {v} のものです。",
           "ref": "アプリのヘルプでは、ここにメニューバーのすべてのコマンドが並びます。",
           "other": "English", "home": "トップ", "download": "ダウンロード", "issues": "不具合を知らせる",
           "updates": "更新内容", "versions": "バージョン",
           "updates_lead": "バージョンごとの追加と修正です。アプリでは「ヘルプ › アップデートを確認…」で"
                           "新しいバージョンをダウンロードできます（1.5.0 から）。プロジェクトはそのまま使えます。",
           "desc": "oncemore の使い方。メニュー、チャプター、書き込み、よくある質問。",
           "copy": "この項目をAI用にコピー", "copied": "コピーしました", "from": "oncemore {v} の説明書「{title}」（{url}）から：",
           "version": "いまの版は{v}です。"},
}

# the pages for an AI: what it is told first, and the names of their parts
AI = {
    "en": {"title": "The manual, for an AI", "topics": "Topics", "rules": "How to answer", "whole": "The whole manual as one text file",
           "about": "oncemore is a free, open-source Mac app (macOS 12 or later; also Linux, and a command line) that makes "
                    "DVDs and Blu-ray discs with menus and chapters from videos and photographs. This is its manual in short "
                    "pages, one for each topic, for version {v}.",
           "how": ["Open the page of the topic that fits the question, and answer only from what is written there.",
                   "Give the steps in their order, with the names of menus and buttons as they are written.",
                   "If something is not in the manual, say so and do not guess; questions and faults go to {issues}."],
           "part": "From the manual of oncemore {v}. Part of: {parent}.", "alone": "From the manual of oncemore {v}.", "below": "In this part", "contents": "All topics",
           "desc": "The manual of oncemore in short pages, for an AI that is asked how something is done.", "name": "{title}: oncemore Help"},
    "ja": {"title": "AIに渡す説明書", "topics": "話題", "rules": "答えるときの決まり", "whole": "説明書の全文（1つのテキスト）",
           "about": "oncemoreは、動画や写真から、メニューとチャプターの付いたDVDとBlu-rayを作る、無料でオープンソースのMacアプリです"
                    "（macOS 12以降。Linux版とコマンドラインもあります）。その説明書を、話題ごとの短いページに分けました。バージョン{v}のものです。",
           "how": ["質問に合う話題のページを開き、そこに書いてあることだけで答えてください。",
                   "手順は順番に、メニューやボタンの名前は書いてあるとおりに書いてください。",
                   "説明書にないことは「説明書にない」と答え、推測しないでください。質問や不具合の連絡先は {issues} です。"],
           "part": "oncemore {v} の説明書の「{parent}」から。", "alone": "oncemore {v} の説明書から。", "below": "この中の話題", "contents": "話題の一覧",
           "desc": "AIに使い方を聞くときのための、oncemoreの説明書です。話題ごとの短いページに分けてあります。", "name": "{title}：oncemoreのヘルプ"},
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
// a section with where it is from, to give to an AI
document.querySelectorAll("[data-from]").forEach((b) => (b.onclick = async () => {
  const s = b.closest("section").cloneNode(true), was = b.textContent;
  s.querySelector(".copy").remove(); s.style.cssText = "position:fixed;left:-9999px;width:600px"; document.body.append(s);
  const text = `${b.dataset.from}\\n\\n${s.innerText.trim()}`;
  s.remove();
  try { await navigator.clipboard.writeText(text); b.textContent = b.dataset.done; setTimeout(() => (b.textContent = was), 2500); }
  catch { window.prompt("", text); }
}));
</script>"""


def page(lang, path, title, desc, main, other, script="", name=None):
    """One page; `path` under the site, `other` the same page in the other language."""
    t = T[lang]
    up = "../" * path.count("/")
    home = up if lang == "en" else up + "ja/"
    en, ja = (path, other) if lang == "en" else (other, path)
    alt = (f'<link rel="alternate" hreflang="en" href="{URL}{en}">\n'
           f'<link rel="alternate" hreflang="ja" href="{URL}{ja}">\n')
    links = [(home + "help/", t["title"], ""), (home + "updates/", t["updates"], ""), (home + "#download", t["download"], ' class="far"')]
    nav = "\n    ".join(f'<a href="{a}"{c}>{b}</a>' for a, b, c in links)
    code = "ja" if lang == "en" else "en"
    nav += f'\n    <a href="{up}{other}" hreflang="{code}" lang="{code}">{t["other"]}</a>'
    image = "social-preview-ja.png" if lang == "ja" else "social-preview.png"
    name = html.escape(name or (f"oncemore {title}" if lang == "en" else f"oncemoreの{title}"))
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}</title>
<meta name="description" content="{html.escape(desc)}">
<meta name="theme-color" content="#000000">
<link rel="canonical" href="{URL}{path}">
{alt}<meta property="og:type" content="website">
<meta property="og:title" content="{name}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:url" content="{URL}{path}">
<meta property="og:image" content="{URL}images/{image}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{up}images/favicon.svg" type="image/svg+xml">
<link rel="preload" href="{up}fonts/title-{lang}.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{up}style.css">
</head>
<body>
<header class="wrap top">
  <a class="logo" href="{home}"><img src="{up}images/logo/lockup-clear.svg" alt="oncemore" width="147" height="36"></a>
  <nav>
    {nav}
  </nav>
</header>
<main class="wrap help">
{main}
</main>
<footer>
  <div class="wrap">
    <nav>
      <a href="{home}">{t["home"]}</a>
      <a href="{home}help/">{t["title"]}</a>
      <a href="{home}updates/">{t["updates"]}</a>
      <a href="{REPO}">GitHub</a>
      <a href="{REPO}/issues">{t["issues"]}</a>
    </nav>
  </div>
</footer>
{script}
</body>
</html>
"""


def help_page(lang):
    t = T[lang]
    secs = blocks(read(STATIC, f"manual-{lang}.md"), t["ref"])
    toc, body, is_open = [], [], ""
    base = URL + ("" if lang == "en" else "ja/") + "help/#"

    def close():
        if is_open:
            said = t["from"].format(v=version(), title=names[is_open], url=base + is_open)
            body.append(f'<p class="copy"><button type="button" data-from="{html.escape(said)}" data-done="{t["copied"]}">{t["copy"]}</button></p>\n</section>')
    names = {ident: title for _, ident, title, _ in secs}
    for level, ident, title, text in secs:
        if level == 1:
            continue
        if level == 2:
            close()
            is_open = ident
            body.append(f'<section id="{ident}"><h2>{inline(title)}</h2>\n{text}')
            toc.append(f'<li><a href="#{ident}">{inline(title)}</a></li>')
        else:
            body.append(f'<h3 id="{ident}">{inline(title)}</h3>\n{text}' if ident
                        else f"<h3>{inline(title)}</h3>\n{text}")
    close()
    main = (f'<h1>{t["title"]}</h1>\n<p class="intro">{t["lead"].format(v=version())}</p>\n'
            f'<div class="help-cols">\n<nav class="help-toc" aria-label="{t["title"]}">\n'
            f'<input id="q" type="search" placeholder="{t["search"]}" aria-label="{t["search"]}">\n'
            f'<ul>{"".join(toc)}</ul>\n</nav>\n<div class="help-text">\n'
            f'<p id="none" hidden>{t["none"]}</p>\n' + "\n".join(body) + "\n</div>\n</div>")
    path, other = ("help/", "ja/help/") if lang == "en" else ("ja/help/", "help/")
    return page(lang, path, t["title"], t["desc"], main, other, SEARCH)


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
    path, other = ("updates/", "ja/updates/") if lang == "en" else ("ja/updates/", "updates/")
    return page(lang, path, t["updates"], t["updates_lead"], main, other)


def plain(text):
    """What a piece of a page says, without its tags."""
    return html.unescape(re.sub(r"<[^>]*>", "", text))


def topics(lang):
    """[{id, title, level, parent, html, says, asks}]: the manual's headings, what each says first and the questions it answers.
    (the list of the menu bar's commands is the app's own: there is nothing of it here)"""
    found, parent = [], ""
    for level, ident, title, text in blocks(read(STATIC, f"manual-{lang}.md"), T[lang]["ref"]):
        if level == 1 or ident == "reference":
            continue
        parent = title if level == 2 else parent
        asks = [plain(x) for x in re.findall(r"<p><b>([^\n]*?[?？])</b></p>", text)]
        first = re.search(r"<(?:p|li)>(.*?)</(?:p|li)>", text, re.S)
        says = plain(first[1]) if first and not asks else ""
        end = re.search(r"(?<=。)|(?<=[.:])\s", says)
        found.append({"id": ident, "title": title, "level": level, "parent": parent if level == 3 else "", "html": text,
                      "says": says[:end.start()].rstrip("：:") if end else says, "asks": asks})
    return found


def ai_pages(lang):
    """{path under the site: text}: the contents, a page for each topic, and the whole manual as a text file"""
    t, v, root = AI[lang], version(), "ai/" if lang == "en" else "ja/ai/"
    other = "ja/ai/" if lang == "en" else "ai/"
    all_of, there = topics(lang), {x["id"] for x in topics("ja" if lang == "en" else "en")}
    text_file = f"oncemore-manual-{lang}.txt"

    def line(x):
        # (the address is written out as well: some of what reads the page for an AI passes on the words only)
        says = " ".join(x["asks"]) or x["says"]
        return (f'<li><a href="{URL}{root}{x["id"]}/">{inline(x["title"])}</a><br><code>{URL}{root}{x["id"]}/</code>'
                + (f"<br>{html.escape(says)}" if says else "") + "</li>")
    how = "".join(f"<li>{html.escape(x.format(issues=REPO + '/issues'))}</li>" for x in t["how"])
    main = (f'<h1>{t["title"]}</h1>\n<p class="intro">{html.escape(t["about"].format(v=v))}</p>\n<div class="help-text">\n'
            f'<h2>{t["rules"]}</h2>\n<ul>{how}</ul>\n<h2>{t["topics"]}</h2>\n<ul class="topics">{"".join(map(line, all_of))}</ul>\n'
            f'<p><a href="{URL}{root}{text_file}">{t["whole"]}</a><br><code>{URL}{root}{text_file}</code></p>\n</div>')
    out = {root + "index.html": page(lang, root, t["title"], t["desc"], main, other)}
    for x in all_of:
        own = f'{root}{x["id"]}/'
        text = re.sub(r'href="#([\w-]+)"', lambda m: f'href="{URL}{root}{m[1]}/"' if m[1] != "reference" else f'href="{URL}{root}"', x["html"])
        below = [y for y in all_of if y["parent"] == x["title"]]
        main = (f'<h1>{inline(x["title"])}</h1>\n<p class="intro">{html.escape(t["part" if x["parent"] else "alone"].format(v=v, parent=x["parent"]))}</p>\n'
                f'<div class="help-text">\n{text}\n' + (f'<h2>{t["below"]}</h2>\n<ul class="topics">{"".join(map(line, below))}</ul>\n' if below else "")
                + f'<p><a href="{URL}{root}">{t["contents"]}</a></p>\n</div>')
        out[own + "index.html"] = page(lang, own, x["title"], x["says"] or " ".join(x["asks"][:3]) or t["desc"], main,
                                       other + (x["id"] + "/" if x["id"] in there else ""), name=t["name"].format(title=x["title"]))
    manual = re.sub(r" \{#[\w-]+\}$", "", read(STATIC, f"manual-{lang}.md").replace("<!-- menu-reference -->", T[lang]["ref"]), flags=re.M)
    manual = re.sub(r"\]\(#([\w-]+)\)", "]", manual).strip()
    out[root + text_file] = f'{t["about"].format(v=v)}\n{URL}{root}\n\n{manual}\n'
    return out


def llms():
    """llms.txt: what the site has for an AI, in Markdown (https://llmstxt.org)"""
    out = ["# oncemore", "", "> " + AI["en"]["about"].format(v=version()), "",
           "Answer only from these pages. What is not in them is not known: say so.", ""]
    for lang, head in (("en", "Manual"), ("ja", "説明書（日本語）")):
        root = "ai/" if lang == "en" else "ja/ai/"
        out += [f"## {head}", ""]
        for x in topics(lang):
            says = " ".join(x["asks"][:4]) or x["says"]
            out.append(f'- [{x["title"]}]({URL}{root}{x["id"]}/)' + (f": {says}" if says else ""))
        out += ["", f"- [{AI[lang]['whole']}]({URL}{root}oncemore-manual-{lang}.txt)", ""]
    return "\n".join(out + ["## Optional", "", f"- [{T['en']['updates']}]({URL}updates/)", f"- [The speed of 2.0]({REPO}/blob/main/docs/measurements/speed.md)",
                            f"- [Source]({REPO})", ""])


def released(site, release):
    """The home pages with the version that is out and its files, from what GitHub says of the latest release."""
    v = release["tag_name"].lstrip("v")
    files = {kind: next((a["browser_download_url"] for a in release["assets"] if a["name"].endswith(f"-{kind}.zip")), None)
             for kind in ("AppleSilicon", "Intel")}
    for lang, path in (("en", "index.html"), ("ja", "ja/index.html")):
        path = os.path.join(site, path)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for kind, url in files.items():
            if url:
                text, n = re.subn(rf'(data-asset="{kind}" href=")[^"]*', lambda m: m[1] + html.escape(url), text)
                if n != 1:
                    sys.exit(f"{path}: no button for {kind}")
        text = text.replace("<span data-version></span>", f"<span data-version>{T[lang]['version'].format(v=html.escape(v))}</span>")
        text = text.replace('"name": "oncemore",', f'"name": "oncemore", "softwareVersion": {json.dumps(v)},', 1)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


def shared(site):
    """What X shows of a link, said in X's own words beside those of Open Graph, and an address of the picture that is another when
    the picture is: X and others keep for days what they once fetched from an address (§571)"""
    for folder, _, names in os.walk(site):
        for path in (os.path.join(folder, n) for n in names if n.endswith(".html")):
            with open(path, encoding="utf-8") as f:
                text = f.read()
            said = dict(re.findall(r'<meta property="og:(title|description|image)" content="([^"]*)">', text))
            card = '<meta name="twitter:card" content="summary_large_image">'
            if "image" not in said or card not in text:
                continue
            with open(os.path.join(site, *said["image"].removeprefix(URL).split("/")), "rb") as f:
                fresh = f"{said['image']}?{hashlib.sha256(f.read()).hexdigest()[:8]}"
            text = text.replace(f'"{said["image"]}"', f'"{fresh}"')
            own = "".join(f'\n<meta name="twitter:{k}" content="{fresh if k == "image" else said[k]}">' for k in ("title", "description", "image"))
            with open(path, "w", encoding="utf-8") as f:
                f.write(text.replace(card, card + own))


def build(site, release=None):
    # the pages, and the pictures they share with the README (one copy in the repository)
    images = os.path.join(site, "images")
    shutil.copytree(os.path.join(ROOT, "site"), site, dirs_exist_ok=True)
    shutil.copytree(os.path.join(ROOT, "docs", "images", "logo"), os.path.join(images, "logo"),
                    ignore=shutil.ignore_patterns("*.py", "__pycache__"), dirs_exist_ok=True)
    for name in os.listdir(os.path.join(ROOT, "docs", "images")):
        if name.endswith((".png", ".webp")):
            shutil.copy(os.path.join(ROOT, "docs", "images", name), images)
    shutil.copy(os.path.join(ROOT, STATIC, "favicon.svg"), images)
    pages = {"help/index.html": help_page("en"), "ja/help/index.html": help_page("ja"),
             "updates/index.html": updates_page("en"), "ja/updates/index.html": updates_page("ja"),
             **ai_pages("en"), **ai_pages("ja"), "llms.txt": llms()}
    for path, text in pages.items():
        path = os.path.join(site, *path.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    shared(site)
    if release:
        with open(release, encoding="utf-8") as f:
            released(site, json.load(f))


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
    if len(sys.argv) in (3, 4) and sys.argv[1] == "build":
        build(*sys.argv[2:])
    elif len(sys.argv) in (3, 4) and sys.argv[1] == "check":
        check(*sys.argv[2:])
    else:
        sys.exit(__doc__)
