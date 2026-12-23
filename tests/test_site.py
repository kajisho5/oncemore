"""The project site (site/, published by .github/workflows/pages.yml): every
page links only to files that will be there, the two languages point to each
other, and the sharing image is the one in the repository."""

import os
import re
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
SITE = os.path.join(ROOT, "site")
PAGES = {"index.html": "en", os.path.join("ja", "index.html"): "ja"}
URL = "https://kajisho5.github.io/oncemore/"


def published(rel):
    """Where a site path comes from (the workflow copies docs/images in)."""
    if rel.startswith("images/"):
        name = rel[len("images/"):]
        if name == "favicon.svg":
            return os.path.join(ROOT, "oncemore", "gui", "static", "favicon.svg")
        return os.path.join(ROOT, "docs", "images", name)
    return os.path.join(SITE, rel)


class TestSite(unittest.TestCase):
    def read(self, page):
        with open(os.path.join(SITE, page), encoding="utf-8") as f:
            return f.read()

    def test_local_links_resolve(self):
        for page in PAGES:
            html = self.read(page)
            base = os.path.dirname(page)
            for ref in re.findall(r'(?:src|href)="([^"#]+)(?:#[^"]*)?"', html):
                if ref.startswith(("https://", "mailto:")):
                    continue
                rel = os.path.normpath(os.path.join(base, ref)).replace(os.sep, "/")
                path = published(rel)
                if rel in ("help", "updates", "ja/help", "ja/updates"):
                    continue                    # (made at publication: TestHelpPages)
                if ref.endswith("/"):
                    path = os.path.join(SITE, rel, "index.html") if rel != "." else \
                        os.path.join(SITE, "index.html")
                self.assertTrue(os.path.exists(path), f"{page}: {ref} -> {path}")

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
        self.assertNotRegex(css, r"@import|url\(")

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

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "site_help", os.path.join(ROOT, "tools", "site_help.py"))
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)
        cls.dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        cls.tool.build(cls.dir.name)

    def read(self, page):
        with open(os.path.join(self.dir.name, page, "index.html"), encoding="utf-8") as f:
            return f.read()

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

    def test_links_lead_somewhere(self):
        for page in ("help", "updates", "ja/help", "ja/updates"):
            for ref in re.findall(r'(?:src|href)="([^"#]+)"', self.read(page)):
                if ref.startswith("https://"):
                    continue
                rel = os.path.normpath(os.path.join(page, ref)).replace(os.sep, "/")
                made = os.path.join(self.dir.name, rel, "index.html")
                there = published(rel) if not ref.endswith("/") else \
                    os.path.join(SITE, rel, "index.html")
                self.assertTrue(os.path.exists(made) or os.path.exists(there), f"{page}: {ref}")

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
