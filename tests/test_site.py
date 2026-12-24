"""The project site (site/, put together by tools/site_help.py and published by .github/workflows/pages.yml): every
page links only to files that will be there, the two languages are one page and point to each other, the sharing image
is the one in the repository, and the help is the app's own, for people and for an AI."""

import hashlib
import html
import json
import os
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
PAGES = {"index.html": "en", os.path.join("ja", "index.html"): "ja"}
URL = "https://kajisho5.github.io/oncemore/"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import site_help  # noqa: E402

#: the site as it is published
OUT = None


def setUpModule():
    global OUT
    made = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(made.cleanup)
    OUT = made.name
    site_help.build(OUT)


def built(path):
    with open(os.path.join(OUT, path), encoding="utf-8") as f:
        return f.read()


def every_page():
    """The path of each page of the site, `ja/help/index.html`"""
    return sorted(os.path.relpath(os.path.join(folder, name), OUT).replace(os.sep, "/")
                  for folder, _, names in os.walk(OUT) for name in names if name.endswith(".html"))


def published(rel):
    return os.path.join(OUT, rel)


class Page(HTMLParser):
    """What a page is made of: `tags` [(tag, {attribute: value})], `ids`, and `links`, what it names of its own site"""

    def __init__(self, text):
        super().__init__()
        self.tags, self.ids, self.links, self.words, self.open = [], set(), [], {}, []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        at = dict(attrs)
        self.tags.append((tag, at))
        if "id" in at:
            self.ids.add(at["id"])
        for name in ("href", "src", "poster"):
            if name in at:
                self.links.append(at[name])
        for name in ("srcset", "imagesrcset"):
            self.links += [x.split()[0] for x in at.get(name, "").split(",") if x.strip()]
        if tag not in ("img", "br", "wbr", "meta", "link", "source", "input"):
            self.open.append(len(self.tags) - 1)

    def handle_endtag(self, tag):
        while self.open and self.tags[self.open.pop()][0] != tag:
            pass

    def handle_data(self, text):
        for n in self.open:                      # (what each element says, with what is in it)
            self.words[n] = self.words.get(n, "") + text


class TestSite(unittest.TestCase):
    def read(self, page):
        with open(os.path.join(SITE, page), encoding="utf-8") as f:
            return f.read()

    def test_every_link_leads_somewhere(self):
        """Of every page, the help, the pages for an AI and their sections included"""
        pages = {path: Page(built(path)) for path in every_page()}
        self.assertGreater(len(pages), 100)
        for path, page in pages.items():
            for ref in page.links:
                own = ref[len(URL):] if ref.startswith(URL) else None
                if own is None and re.match(r"(https://|mailto:|data:)", ref):
                    continue
                name, _, ident = (own if own is not None else ref).partition("#")
                rel = os.path.normpath(os.path.join("" if own is not None else os.path.dirname(path), name)).replace(os.sep, "/") if name or own is not None else path
                if name.endswith("/") or own == "" or rel == ".":
                    rel = os.path.normpath(os.path.join(rel, "index.html")).replace(os.sep, "/")
                self.assertTrue(os.path.isfile(published(rel)), f"{path}: {ref}")
                if ident:
                    self.assertIn(ident, pages[rel].ids, f"{path}: {ref}")

    def test_both_languages_are_one_page(self):
        """The same parts in the same order, and the same script: what is changed in one is changed in the other (§560)"""
        def parts(page):
            # (where a line may break differs, and nothing else)
            return [(tag, at.get("class"), at.get("id"), sorted(k for k in at if k.startswith("data-")), sorted(at)) for tag, at in Page(self.read(page)).tags
                    if tag not in ("wbr", "br") and at.get("class") != "nb"]
        en, ja = (parts(p) for p in PAGES)
        for a, b in zip(en, ja):
            self.assertEqual(a, b)
        self.assertEqual(len(en), len(ja))
        scripts = [re.findall(r"<script>(.*?)</script>", self.read(p), re.S) for p in PAGES]
        self.assertEqual(scripts[0], scripts[1])
        self.assertEqual(len(scripts[0]), 1)

    def test_everything_has_a_name(self):
        """What can be pressed says what it is, and a picture says what it shows."""
        for path in ("index.html", "ja/index.html", "help/index.html", "ja/help/index.html", "ai/index.html"):
            page = Page(built(path))
            for n, (tag, at) in enumerate(page.tags):
                if tag in ("a", "button"):
                    pictures = any(t == "img" and a.get("alt") for t, a in page.tags[n + 1:n + 2])
                    self.assertTrue(at.get("aria-label") or page.words.get(n, "").strip() or pictures, (path, tag, at))
                if tag == "img":
                    # (what is only there to be looked at says so itself: the opening picture, the light round the television)
                    self.assertTrue(at.get("alt") or at.get("alt") == "" and (at.get("class") == "glow" or at["src"].endswith("art/hero.webp")
                                                                            or "menus/" in at["src"]), (path, at))

    def test_headings_have_their_letters(self):
        """The headings' fonts hold only the letters they need: a new word needs
        `python tools/site_pictures.py fonts` (§560)."""
        import site_pictures
        for lang, (font, licence) in site_pictures.TITLES.items():
            with open(os.path.join(SITE, "fonts", f"title-{lang}.txt"), encoding="utf-8") as f:
                self.assertEqual(site_pictures.headings(lang) - set(f.read()), set(), lang)
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "oncemore", "fonts", font)))
            self.assertTrue(os.path.isfile(os.path.join(SITE, "fonts", licence)))      # (the OFL goes with the font)

    def test_the_pictures_can_be_made_again(self):
        """What they are drawn from is in the repository: a rule for folders named demo had kept it out (§569)"""
        import site_pictures
        for name in {n for part in site_pictures.PARTS for n, _ in part}:
            self.assertTrue(os.path.isfile(os.path.join(site_pictures.IMAGES, "demo", name + ".jpg")), name)

    def test_the_televisions_discs(self):
        """Each menu's keys lead to its own buttons, every button and page can be reached, and what they show is there."""
        page = Page(self.read("index.html"))
        names = [at["data-disc"] for _, at in page.tags if "data-disc" in at]
        self.assertEqual(len(names), 4)
        for name in names:
            self.assertTrue(os.path.isfile(os.path.join(SITE, "menus", name + ".mp4")))
            for lang in ("en", "ja"):
                folder = os.path.join(SITE, "menus", f"{name}-{lang}")
                with open(os.path.join(folder, "menu.json"), encoding="utf-8") as f:
                    menu = json.load(f)
                seen, front = {"a"}, ["a"]
                while front:
                    here = front.pop()
                    buttons = menu[here]["buttons"]
                    for file in (f"{here}.webp", f"{here}-on.webp"):
                        self.assertTrue(os.path.isfile(os.path.join(folder, file)), (name, lang, file))
                    reached, way = {menu[here]["first"]}, [menu[here]["first"]]
                    while way:
                        for n in buttons[way.pop()]["go"]:
                            if n not in reached:
                                reached.add(n)
                                way.append(n)
                    self.assertEqual(reached, set(range(len(buttons))), (name, lang, here))
                    for b in buttons:
                        what, _, to = b["do"].partition(":")
                        self.assertIn(what, ("playall", "title", "chapter", "page"))
                        if what == "page" and to not in seen:
                            seen.add(to)
                            front.append(to)
                self.assertEqual(seen, {k for k in menu if len(k) == 1}, (name, lang))

    def test_the_readmes_show_the_same_pictures(self):
        shown = {}
        for lang, name in (("en", "README.md"), ("ja", "README.ja.md")):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                pictures = re.findall(r"docs/images/[\w./-]+\.(?:png|webp|svg)", f.read())
            for path in pictures:
                self.assertTrue(os.path.isfile(os.path.join(ROOT, path)), path)
            shown[lang] = [re.sub(r"-(en|ja)(?=\.)", "", p) for p in pictures]
        self.assertEqual(shown["en"], shown["ja"])
        self.assertGreater(len(shown["en"]), 4)

    def test_sharing_image(self):
        for page, lang in PAGES.items():
            html = self.read(page)
            self.assertIn(f'<html lang="{lang}">', html)
            image = re.search(r'property="og:image" content="([^"]+)"', html)[1]
            self.assertTrue(image.startswith(URL + "images/"), image)
            with open(published(image[len(URL):]), "rb") as f:
                head = f.read(24)
            # a PNG of 1280 x 640, the size GitHub and X show best
            self.assertEqual((head[:8], int.from_bytes(head[16:20], "big"),
                              int.from_bytes(head[20:24], "big")),
                             (b"\x89PNG\r\n\x1a\n", 1280, 640))
            self.assertLess(os.path.getsize(published(image[len(URL):])), 1_000_000)
            self.assertIn('name="twitter:card" content="summary_large_image"', html)
            # both languages name each other
            self.assertIn(f'hreflang="en" href="{URL}"', html)
            self.assertIn(f'hreflang="ja" href="{URL}ja/"', html)

    def test_what_x_shows_of_a_link(self):
        """Every page says it in X's own words too, with the picture's address changing with the picture (§571)."""
        for page in every_page():
            with self.subTest(page):
                text = built(page)
                said = dict(re.findall(r'<meta property="og:(\w+)" content="([^"]*)">', text))
                x = dict(re.findall(r'<meta name="twitter:(\w+)" content="([^"]*)">', text))
                self.assertEqual(x, {"card": "summary_large_image", **{k: said[k] for k in ("title", "description", "image")}})
                self.assertTrue(all(x.values()), x)
                address, mark = x["image"].removeprefix(URL).split("?")
                with open(os.path.join(OUT, *address.split("/")), "rb") as f:
                    self.assertEqual(mark, hashlib.sha256(f.read()).hexdigest()[:8])

    def test_no_other_server(self):
        """The site asks no other server for anything: no script, style, font or picture from another host (§495)."""
        pages = {page: self.read(page) for page in PAGES}
        with open(os.path.join(ROOT, "tools", "site_help.py"), encoding="utf-8") as f:
            pages["site_help.py"] = f.read()
        for page, html in pages.items():
            for tag in re.findall(r"<(?:link|script|img|iframe|source|video|audio)\b[^>]*>", html):
                if re.search(r'rel="(?:canonical|alternate)"', tag):
                    continue                    # (an address said, nothing fetched)
                self.assertNotRegex(tag, r'(?:src|href|srcset)="(?:https?:)?//', page)
        with open(os.path.join(SITE, "style.css"), encoding="utf-8") as f:
            css = f.read()
        # (the headings' two fonts lie beside it, with their licence: test_headings_have_their_letters)
        self.assertNotRegex(css, r"@import")
        fonts = [x.strip("\"'") for x in re.findall(r"url\(([^)]*)\)", css)]
        self.assertEqual(sorted(fonts), ["fonts/title-en.woff2", "fonts/title-ja.woff2"])
        for font in fonts:
            self.assertTrue(os.path.isfile(os.path.join(SITE, font)))

    def test_brand_ink_is_the_app_s(self):
        with open(os.path.join(SITE, "style.css"), encoding="utf-8") as f:
            ink = re.search(r"--ink: (#\w+)", f.read())[1]
        with open(os.path.join(ROOT, "oncemore", "gui", "static", "tokens.css"), encoding="utf-8") as f:
            self.assertIn(f"--brand-ink: {ink};", f.read())

    def test_no_third_party_product_names(self):
        for page in PAGES:
            html = self.read(page).lower()
            for name in ("encore", "adobe", "final cut", "dvd studio", "idvd", "dvdstyler"):
                self.assertNotIn(name, html, page)

    def test_share_links(self):
        # §434: each page offers X, Bluesky and copying its own address, with no
        # third-party script (the links open the services' own forms)
        from urllib.parse import unquote
        for page, lang in PAGES.items():
            html = self.read(page)
            own = URL if lang == "en" else URL + "ja/"
            self.assertIn(f'<link rel="canonical" href="{own}">', html)
            share = re.search(r'<div class="share" role="group"[^>]*>(.*?)</div>', html, re.S)
            self.assertIsNotNone(share, page)
            block = share[1]
            x = re.search(r'href="(https://x\.com/intent/post\?[^"]+)"', block)
            self.assertIsNotNone(x, page)
            self.assertIn("url=" + own.replace(":", "%3A").replace("/", "%2F"), x[1])
            bs = re.search(r'href="(https://bsky\.app/intent/compose\?text=[^"]+)"', block)
            self.assertIsNotNone(bs, page)
            self.assertTrue(unquote(bs[1]).endswith(" " + own), page)
            self.assertIn(f'data-copy="{own}"', block)
            self.assertNotRegex(html, r'<script[^>]+src=', page)


class TestHelpPages(unittest.TestCase):
    """The help and the updates on the site, made from the app's manual and
    the release notes by tools/site_help.py (DECISIONS §443)."""

    tool = site_help

    def read(self, page):
        return built(os.path.join(page, "index.html"))

    def test_every_section_of_the_manual_is_there(self):
        from oncemore import __version__
        for page, lang in (("help", "en"), ("ja/help", "ja")):
            html = self.read(page)
            with open(os.path.join(ROOT, "oncemore", "gui", "static", f"manual-{lang}.md"),
                      encoding="utf-8") as f:
                want = re.findall(r"^#{2,3} .*\{#([\w-]+)\}$", f.read(), re.M)
            ids = re.findall(r'<(?:section|h3) id="([\w-]+)"', html)
            self.assertEqual(ids, want)
            self.assertEqual(set(re.findall(r'href="#([\w-]+)"', html)) - set(ids), set())
            self.assertIn(__version__, html)
            # nothing of the Markdown is left over
            text = re.sub(r"<script.*?</script>|<code>.*?</code>", "", html, flags=re.S)
            self.assertNotRegex(text, r"\*\*|\]\(|\{#")

    def test_updates_have_this_version_first(self):
        from oncemore import __version__
        for page, install in (("updates", "Install"), ("ja/updates", "インストール")):
            html = self.read(page)
            self.assertEqual(re.findall(r'<section id="[^"]+"><h2>([^<]+)</h2>', html)[0], __version__)
            self.assertNotIn(f"<h3>{install}", html)
        self.assertIsNone(re.search("[ぁ-ん]", re.sub("<header.*?</header>", "", self.read("updates"),
                                                     flags=re.S)))

    def test_italic_without_a_space_before_it(self):
        # Japanese has none; the app's help showed the asterisks
        self.assertEqual(self.tool.inline("移ると*選択中の色*で、`*` で a*b*c"),
                         "移ると<i>選択中の色</i>で、<code>*</code> で a*b*c")
        with open(os.path.join(ROOT, "oncemore", "gui", "static", "app.js"), encoding="utf-8") as f:
            self.assertIn(r"/(^|[^\w*>])\*([^*\s][^*]*)\*/g", f.read())

    def test_a_release_without_help_is_refused(self):
        js, en, ja = "oncemore/gui/static/app.js", *self.tool.MANUALS
        self.assertTrue(self.tool.problems({js}, ""))
        self.assertTrue(self.tool.problems({js, en}, ""))
        self.assertEqual(self.tool.problems({js, en, ja}, ""), [])
        self.assertEqual(self.tool.problems({"oncemore/psd.py"}, ""), [])
        self.assertEqual(self.tool.problems({js}, "<!-- help: no change needed: a fix -->"), [])
        self.assertTrue(self.tool.problems({js}, "<!-- help: no change needed: -->"))

    def test_the_workflows_run_it(self):
        def flow(name):
            with open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8") as f:
                return f.read()
        pages, release = flow("pages.yml"), flow("release.yml")
        self.assertIn("python3 tools/site_help.py build _site", pages)
        for path in ("oncemore/gui/static/manual-*.md", "docs/release-notes/**", "oncemore/__init__.py"):
            self.assertIn(f'"{path}"', pages)
        self.assertIn('python3 tools/site_help.py check "$TAG"', release)
        # (the pictures and the pages of site/ are put there by the same command; a release starts it, for its version
        # and its files are on the home pages; §560)
        self.assertIn("site_help.py build _site release.json", pages)
        self.assertIn("/releases/latest", pages)
        self.assertIn("gh workflow run pages.yml", release)
        self.assertRegex(release, r"actions: write")


class TestForAnAi(unittest.TestCase):
    """The manual once more for an AI: a page of contents, a short page for each topic, and one text file (§560)"""

    def test_each_topic_has_a_short_page(self):
        for lang, root in (("en", "ai/"), ("ja", "ja/ai/")):
            with open(os.path.join(ROOT, "oncemore", "gui", "static", f"manual-{lang}.md"), encoding="utf-8") as f:
                want = [x for x in re.findall(r"^#{2,3} .*\{#([\w-]+)\}$", f.read(), re.M) if x != "reference"]
            index = built(root + "index.html")
            self.assertEqual(re.findall(rf'<a href="{URL}{root}([\w-]+)/">', index), want)
            # (the addresses are written out too: what reads a page for an AI may pass on its words alone)
            for x in want:
                self.assertIn(f"<code>{URL}{root}{x}/</code>", index)
                self.assertLess(len(built(f"{root}{x}/index.html")), 60_000, x)

    def test_nothing_of_the_manual_is_missing(self):
        """A page's words are the section's of the help."""
        def words(text):
            return re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]*>", "", text)))
        for lang, base in (("en", ""), ("ja", "ja/")):
            for x in site_help.topics(lang):
                self.assertIn(words(x["html"]), words(built(f"{base}ai/{x['id']}/index.html")), x["id"])
                self.assertIn(words(x["html"]), words(built(f"{base}help/index.html")), x["id"])

    def test_the_whole_manual_in_one_file(self):
        for lang, root in (("en", "ai/"), ("ja", "ja/ai/")):
            text = built(f"{root}oncemore-manual-{lang}.txt")
            for x in site_help.topics(lang):
                self.assertIn(f"# {x['title']}\n", text)
            self.assertNotRegex(text, r"\{#|\]\(#|<!--")
            self.assertIn(URL + root, text)

    def test_llms_txt(self):
        text = built("llms.txt")
        self.assertTrue(text.startswith("# oncemore\n\n> "))
        links = re.findall(r"\]\((https://[^)]+)\)", text)
        self.assertGreater(len(links), 100)
        for link in links:
            if link.startswith(URL):
                path = link[len(URL):]
                self.assertTrue(os.path.isfile(published(path + "index.html" if path.endswith("/") else path)), link)

    def test_the_text_to_copy_names_the_contents(self):
        for page, lang in PAGES.items():
            root = "ai/" if lang == "en" else "ja/ai/"
            text = built(page.replace(os.sep, "/"))
            ident = re.search(r'data-copy-of="([\w-]+)"', text)[1]
            said = re.search(rf'id="{ident}"[^>]*>(.*?)</', text, re.S)[1]
            self.assertIn(f"{URL}{root} ", said + " ")


class TestReleased(unittest.TestCase):
    """The version and the files on the home pages are those of the latest release that is out (§560)."""

    def site(self, **more):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        name = os.path.join(folder.name, "release.json")
        at = "https://github.com/kajisho5/oncemore/releases/download/v9.8.7/"
        with open(name, "w", encoding="utf-8") as f:
            json.dump({"tag_name": "v9.8.7", "assets": [{"name": n, "browser_download_url": at + n} for n in
                       ("Oncemore-9.8.7-AppleSilicon.zip", "Oncemore-9.8.7-Intel.zip", "SHA256SUMS")], **more}, f)
        out = os.path.join(folder.name, "site")
        site_help.build(out, name)
        return out

    def test_the_buttons_lead_to_its_files(self):
        out = self.site()
        for page, said in (("index.html", "The current version is 9.8.7."), ("ja/index.html", "いまの版は9.8.7です。")):
            with open(os.path.join(out, page), encoding="utf-8") as f:
                text = f.read()
            for kind in ("AppleSilicon", "Intel"):
                self.assertEqual(text.count(f"/v9.8.7/Oncemore-9.8.7-{kind}.zip"), 1)
            self.assertIn(said, text)
            data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)[1])
            self.assertEqual(data["softwareVersion"], "9.8.7")

    def test_without_one_they_lead_to_its_page(self):
        for page in ("index.html", "ja/index.html"):
            self.assertEqual(re.findall(r'data-asset="\w+" href="([^"]+)"', built(page)), [site_help.REPO + "/releases/latest"] * 2)
