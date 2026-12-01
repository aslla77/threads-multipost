import os
import re
import tempfile
import unittest
from unittest import mock

from threads_cli import checks, drafts, preview

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "draft_sample.json")
ACCOUNTS = {"kr": {"username": "krname", "token": "TOKENXYZ"}, "en": {"username": "enname", "token": "TOKENXYZ"}}
QUOTAS = {a: {"posts_used": 10, "posts_total": 250, "replies_used": 0, "replies_total": 1000} for a in ACCOUNTS}
DAYS = {"kr": 60.4, "en": None}


def render(draft, issues=None, **kw):
    return preview.render(draft, kw.get("accounts", ACCOUNTS), issues or [], kw.get("quotas", QUOTAS),
                          kw.get("days", DAYS), kw.get("lang", "ko"))


def banner(html):
    return re.search(r'<div class="target">.*?</div>', html).group(0)


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.draft = drafts.load_draft(FIXTURE)

    def test_render_has_rows_and_replies(self):
        html = render(self.draft)
        self.assertIn("@krname", html)
        self.assertIn("@enname", html)
        self.assertIn("답글 2개", html)
        self.assertIn("<details", html)
        self.assertIn("한도 남음 240/250 · 토큰 60일", html)

    def test_targets_banner(self):
        html = render(self.draft, lang="en")
        self.assertIn("Posting to:", html)
        self.assertIn("@krname, @enname", html)
        self.assertIn("2 accounts", html)
        self.assertLess(html.index("Posting to:"), html.index("<h1>"))
        self.assertIn("게시할 계정:", render(self.draft))
        self.assertIn("@kr", preview.render(self.draft, {}, [], {}, {}, "en"))

    def test_render_en_default(self):
        html = preview.render(self.draft, ACCOUNTS, [], QUOTAS, DAYS)
        self.assertIn('lang="en"', html)
        self.assertIn("2 replies", html)
        self.assertIn("Will be posted", html)
        self.assertIn("2 accounts ·", html)
        self.assertIn("240/250 left · token expires in 60 days", html)
        self.assertIn("This is the original text in the author&#x27;s language.", html)
        self.assertNotIn("답글", html)
        self.assertNotIn("올릴 글", html)

    def test_render_en_single_reply(self):
        posts = list(self.draft.posts)
        posts[0] = posts[0]._replace(replies=posts[0].replies[:1])
        self.assertIn("1 reply<", render(self.draft._replace(posts=posts), lang="en"))

    def test_render_en_singulars(self):
        one = self.draft._replace(posts=self.draft.posts[:1])
        html = render(one, [checks.Issue("kr", "error", "x")], lang="en", days={"kr": 1.2})
        self.assertIn("1 account<", banner(html))
        self.assertIn(">1 account · posts all at once", html)
        self.assertIn("Cannot post: 1 error<", html)
        self.assertIn("token expires in 1 day<", html)
        two = render(self.draft, [checks.Issue("kr", "error", "x"), checks.Issue("en", "error", "y")], lang="en")
        self.assertIn("Cannot post: 2 errors<", two)

    def test_banner_fragment(self):
        accounts = {"kr": {"username": "<b>x"}, "en": {"token": "T"}, "jp": {"username": "jpname"}}
        b = banner(render(self.draft, accounts=accounts, lang="en"))
        self.assertIn("@&lt;b&gt;x, @en", b)
        self.assertNotIn("<b>x", b)
        self.assertNotIn("jpname", b)
        self.assertNotIn("@jp", b)

    def test_translation_strings(self):
        zh = render(self.draft, lang="zh-Hant")
        for s in ("翻譯／在地化", "釋義", "剩餘額度 240/250 · 權杖剩 60 天", "這是以作者語言撰寫的原文。"):
            self.assertIn(s, zh)
        ja = render(self.draft, lang="ja")
        for s in ("意味", "残り 240/250 · トークン残り60日",
                  "2アカウント · 承認すると一括投稿 · 返信は各投稿の下に個別に投稿されます"):
            self.assertIn(s, ja)
        posts = list(self.draft.posts)
        posts[0] = posts[0]._replace(media_type="VIDEO", media_path="/a/b/clip.mp4", ai=True)
        self.assertIn("AI生成ラベル", render(self.draft._replace(posts=posts), lang="ja"))

    def test_render_ko_labels(self):
        html = render(self.draft)
        self.assertIn("답글 2개", html)
        self.assertIn("올릴 글", html)

    def test_other_langs(self):
        self.assertIn("返信2件", render(self.draft, lang="ja"))
        self.assertIn("2 則回覆", render(self.draft, lang="zh-Hant"))
        self.assertIn("投稿先：", render(self.draft, lang="ja"))
        self.assertIn("發佈到：", render(self.draft, lang="zh-Hant"))

    def test_missing_alias_still_renders(self):
        html = preview.render(self.draft, {}, [], {}, {})
        self.assertIn("@kr", html)

    def test_escapes_html(self):
        posts = list(self.draft.posts)
        posts[0] = posts[0]._replace(text="<script>x</script>")
        html = render(self.draft._replace(posts=posts))
        self.assertNotIn("<script>x", html)
        self.assertIn("&lt;script&gt;", html)

    def test_no_token_in_html(self):
        self.assertNotIn("TOKENXYZ", render(self.draft))

    def test_error_banner(self):
        html = render(self.draft, [checks.Issue("kr", "error", "문제")])
        self.assertIn("게시 불가: 오류 1개", html)
        self.assertNotIn("게시 불가", render(self.draft, [checks.Issue("kr", "warn", "주의")]))

    def test_media_and_ai_label(self):
        posts = list(self.draft.posts)
        posts[0] = posts[0]._replace(media_type="VIDEO", media_path="/a/b/clip.mp4", ai=True)
        html = render(self.draft._replace(posts=posts))
        self.assertIn("clip.mp4", html)
        self.assertIn("영상", html)
        self.assertIn("AI", html)

    def test_write_opens_file_url_with_webbrowser(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.json")
            with mock.patch("webbrowser.open") as wb:
                out = preview.write_and_open(self.draft._replace(path=path), "<p>hi</p>")
            wb.assert_called_once_with("file://" + os.path.abspath(out))
            with mock.patch("webbrowser.open") as wb:
                preview.write_and_open(self.draft._replace(path=path), "<p>hi</p>", open_browser=False)
            wb.assert_not_called()

    def test_write_without_open(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.json")
            out = preview.write_and_open(self.draft._replace(path=path), "<p>hi</p>", open_browser=False)
            self.assertEqual(out, path + ".preview.html")
            with open(out, encoding="utf-8") as f:
                self.assertEqual(f.read(), "<p>hi</p>")


    def test_media_size_and_hash_prefix(self):
        post = self.draft.posts[0]._replace(media_type="IMAGE", media_path="/tmp/x/pic.jpg")
        draft = self.draft._replace(posts=[post])
        html = preview.render(draft, ACCOUNTS, [], QUOTAS, DAYS, "en",
                              digests={"/tmp/x/pic.jpg": (2 * 1048576, "abcdef0123456789")})
        self.assertIn("pic.jpg (2.0 MB, sha256 abcdef01)", html)
        self.assertNotIn("abcdef0123", html)
        self.assertIn("pic.jpg</div>", render(draft, lang="en"))


if __name__ == "__main__":
    unittest.main()
