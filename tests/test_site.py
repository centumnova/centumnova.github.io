import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from build import ROOT, SITE, app_cards

OUTPUT = ROOT / "_site"


class Document(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = []
        self.ids = set()
        self.language = None
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html":
            self.language = attrs.get("lang")
        if "id" in attrs:
            self.ids.add(attrs["id"])
        for name in ("href", "src"):
            if name in attrs:
                self.links.append(attrs[name])


class BuiltSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {
            path.relative_to(OUTPUT).as_posix(): Document(path)
            for path in OUTPUT.rglob("*.html")
        }

    def test_each_language_has_main_legal_and_error_pages(self):
        for prefix, language, address in (
            ("", "ko", "경기도 고양시 덕양구 화신로 33"),
            ("en/", "en", "33 Hwasin-ro, Deogyang-gu, Goyang-si, Gyeonggi-do, Republic of Korea"),
        ):
            for name in ("index.html", "privacy/index.html", "terms/index.html", "404.html"):
                with self.subTest(page=prefix + name):
                    self.assertEqual(self.pages[prefix + name].language, language)
            home = (OUTPUT / prefix / "index.html").read_text(encoding="utf-8")
            self.assertIn(address, home)
            self.assertIn("mailto:centumnova@gmail.com", home)

    def test_internal_links_and_fragments_resolve(self):
        for page, document in self.pages.items():
            for link in document.links:
                url = urlsplit(link)
                if url.scheme or url.netloc:
                    continue
                with self.subTest(page=page, link=link):
                    target = unquote(url.path).lstrip("/") if url.path else page
                    if url.path.endswith("/"):
                        target += "index.html"
                    self.assertTrue((OUTPUT / target).is_file())
                    if url.fragment:
                        self.assertIn(url.fragment, self.pages[target].ids)

    def test_glbat_guide_is_linked_and_complete(self):
        for prefix, guide in (("", "/apps/glbat/"), ("en/", "/en/apps/glbat/")):
            with self.subTest(language=prefix or "ko"):
                self.assertIn(guide, self.pages[prefix + "index.html"].links)
                page = (OUTPUT / prefix / "apps/glbat/index.html").read_text(encoding="utf-8")
                for anchor in ("step-1", "step-6", "safety", "faq"):
                    self.assertIn(f'id="{anchor}"', page)
                self.assertIn("play.google.com/store/apps/details?id=com.booknote.app", page)
                self.assertNotIn("&lt;b&gt;", page)

    def test_stylesheet_and_script_links_change_with_their_files(self):
        import hashlib
        for name in ("site.css", "theme.js"):
            digest = hashlib.sha256((ROOT / "assets" / name).read_bytes()).hexdigest()[:10]
            for page, document in self.pages.items():
                if page.startswith("google"):  # Search Console verification file, not a site page
                    continue
                with self.subTest(page=page, asset=name):
                    self.assertIn(f"/assets/{name}?v={digest}", document.links)

    def test_sitemap_lists_only_canonical_pages(self):
        sitemap = ET.parse(OUTPUT / "sitemap.xml")
        locations = {element.text for element in sitemap.iterfind(".//{*}loc")}
        expected = {SITE + path for path in ("/", "/en/", "/privacy/", "/en/privacy/", "/terms/", "/en/terms/",
                                             "/apps/docu-diet/privacy/", "/en/apps/docu-diet/privacy/",
                                             "/apps/glbat/", "/en/apps/glbat/")}
        self.assertEqual(locations, expected)
        for location in locations:
            path = Path(urlsplit(location).path.lstrip("/")) / "index.html"
            self.assertIn(f'href="{location}"', (OUTPUT / path).read_text(encoding="utf-8"))
        self.assertIn(SITE + "/sitemap.xml", (OUTPUT / "robots.txt").read_text(encoding="utf-8"))

    def test_apps_show_play_links_only_when_released(self):
        app = {
            "name": {"en": "Test <app>"},
            "description": {"en": "Test description"},
            "status": "planned",
            "google_play": "https://play.google.com/store/apps/details?id=com.example.app",
            "privacy": {"en": "/en/privacy/"},
        }
        planned = app_cards([app], "en")
        self.assertNotIn("play.google.com", planned)
        self.assertIn("Test &lt;app&gt;", planned)
        self.assertIn('href="/en/privacy/"', planned)
        app["status"] = "released"
        self.assertIn("play.google.com", app_cards([app], "en"))
        app["google_play"] = "javascript:alert(1)"
        with self.assertRaises(ValueError):
            app_cards([app], "en")

    def test_docu_diet_privacy_policy_in_both_languages(self):
        for prefix, language, promise in (
            ("", "ko", "휴대폰 밖으로 보내지 않습니다"),
            ("en/", "en", "never leave your phone"),
        ):
            path = prefix + "apps/docu-diet/privacy/index.html"
            with self.subTest(page=path):
                self.assertEqual(self.pages[path].language, language)
                text = (OUTPUT / path).read_text(encoding="utf-8")
                self.assertIn(promise, text)
                self.assertIn("AdMob", text)
                self.assertIn("https://policies.google.com/technologies/partner-sites", text)
            home = (OUTPUT / prefix / "index.html").read_text(encoding="utf-8")
            self.assertIn("/" + prefix + "apps/docu-diet/privacy/", home)

    def test_app_ads_txt_authorizes_our_admob_account(self):
        lines = (OUTPUT / "app-ads.txt").read_text(encoding="utf-8").splitlines()
        self.assertIn("google.com, pub-8273707768370294, DIRECT, f08c47fec0942fa0", lines)

