import json
import os
import tempfile
import unittest

from threads_cli import drafts

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "draft_sample.json")


class DraftsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, data):
        path = os.path.join(self.tmp.name, "d.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        return path

    def test_load_sample(self):
        d = drafts.load_draft(FIXTURE)
        self.assertEqual(d.posts[0].alias, "kr")
        self.assertEqual(len(d.posts[1].replies), 2)
        self.assertFalse(d.posts[0].ai)
        self.assertIsNone(d.posts[0].media_type)
        self.assertIsNone(d.posts[0].media_path)
        self.assertIsNone(d.posts[0].media_url)

    def test_missing_text_raises(self):
        path = self.write({"posts": [{"alias": "kr", "text": "a"}, {"alias": "en"}]})
        with self.assertRaises(drafts.DraftError) as cm:
            drafts.load_draft(path)
        self.assertIn("Post 2", str(cm.exception))

    def test_bad_media_type_raises(self):
        path = self.write({"posts": [{"alias": "kr", "text": "a",
                                      "media": {"type": "GIF", "path": "/x.gif"}}]})
        with self.assertRaises(drafts.DraftError) as cm:
            drafts.load_draft(path)
        self.assertIn("Post 1", str(cm.exception))

    def test_media_path_absolute(self):
        path = self.write({"posts": [{"alias": "kr", "text": "a",
                                      "media": {"type": "VIDEO", "path": "~/a.mp4"}}]})
        p = drafts.load_draft(path).posts[0]
        self.assertEqual(p.media_type, "VIDEO")
        self.assertEqual(p.media_path, os.path.expanduser("~/a.mp4"))

    def test_invalid_json_and_empty_posts(self):
        bad = os.path.join(self.tmp.name, "bad.json")
        with open(bad, "w") as f:
            f.write("{nope")
        with self.assertRaises(drafts.DraftError):
            drafts.load_draft(bad)
        with self.assertRaises(drafts.DraftError):
            drafts.load_draft(self.write({"posts": []}))
        with self.assertRaises(drafts.DraftError):
            drafts.load_draft(self.write({"title": "x"}))

    def test_empty_text_allowed_only_with_media(self):
        path = self.write({"posts": [{"alias": "kr", "text": "", "media": {"type": "VIDEO", "path": "/a.mp4"}}]})
        self.assertEqual(drafts.load_draft(path).posts[0].text, "")
        with self.assertRaises(drafts.DraftError):
            drafts.load_draft(self.write({"posts": [{"alias": "kr", "text": ""}]}))

    def test_ai_must_be_bool(self):
        for bad in ("true", 1, None):
            path = self.write({"posts": [{"alias": "kr", "text": "a", "ai": bad}]})
            with self.assertRaises(drafts.DraftError) as cm:
                drafts.load_draft(path)
            self.assertIn("ai", str(cm.exception))
        self.assertTrue(drafts.load_draft(self.write({"posts": [{"alias": "kr", "text": "a", "ai": True}]}))
                        .posts[0].ai)

    def test_corrupt_posted_raises(self):
        d = drafts.Draft(os.path.join(self.tmp.name, "d.json"), "t", [])
        for body in ("{nope", "[]", '{"kr": "x"}'):
            with open(drafts.posted_path(d), "w", encoding="utf-8") as f:
                f.write(body)
            with self.assertRaises(drafts.DraftError) as cm:
                drafts.load_posted(d)
            self.assertIn("Posted record file is corrupted", str(cm.exception))

    def test_record_status(self):
        self.assertTrue(drafts.is_posted({"post_id": "1"}))
        self.assertTrue(drafts.is_posted({"status": "posted"}))
        self.assertFalse(drafts.is_posted({"status": "publishing"}))
        self.assertFalse(drafts.is_posted(None))
        self.assertTrue(drafts.is_uncertain({"status": "publishing"}))
        self.assertFalse(drafts.is_uncertain(None))
        self.assertFalse(drafts.is_uncertain({"post_id": "1"}))

    def test_posted_roundtrip(self):
        d = drafts.Draft(os.path.join(self.tmp.name, "d.json"), "t", [])
        self.assertEqual(drafts.load_posted(d), {})
        data = {"kr": {"post_id": "1", "permalink": "u", "replies": ["2"], "failed_replies": []}}
        drafts.save_posted(d, data)
        self.assertEqual(drafts.posted_path(d), d.path + ".posted.json")
        self.assertEqual(drafts.load_posted(d), data)

    def media_draft(self, media):
        return self.write({"posts": [{"alias": "kr", "text": "a", "media": media}]})

    def test_media_url_parsed(self):
        p = drafts.load_draft(self.media_draft({"type": "IMAGE", "url": " https://cdn.example/a.png "})).posts[0]
        self.assertEqual(p.media_url, "https://cdn.example/a.png")
        self.assertIsNone(p.media_path)
        self.assertEqual(p.media_type, "IMAGE")

    def test_media_path_and_url_both_error(self):
        with self.assertRaises(drafts.DraftError) as cm:
            drafts.load_draft(self.media_draft({"type": "IMAGE", "path": "/a.png", "url": "https://x/a.png"}))
        self.assertIn("exactly one", str(cm.exception))

    def test_media_neither_path_nor_url_error(self):
        with self.assertRaises(drafts.DraftError) as cm:
            drafts.load_draft(self.media_draft({"type": "IMAGE"}))
        self.assertIn("exactly one", str(cm.exception))

    def test_http_url_rejected(self):
        for bad in ("http://x/a.png", "ftp://x/a.png", "HTTPS://x/a.png", "https://x/a b.png",
                    "https://x/a\n.png", "https://x/a\x00.png", "x/a.png", ""):
            with self.assertRaises(drafts.DraftError, msg=repr(bad)):
                drafts.load_draft(self.media_draft({"type": "IMAGE", "url": bad}))
        for bad in ("HTTPS://x/a.png", 5):
            with self.assertRaises(drafts.DraftError, msg=repr(bad)):
                drafts.load_draft(self.media_draft({"type": "IMAGE", "url": bad}))


if __name__ == "__main__":
    unittest.main()
