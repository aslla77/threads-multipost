import os
import tempfile
import unittest
from unittest import mock

from threads_cli import checks, config, drafts

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "draft_sample.json")
PROFILE = {"lang": "en", "country": "US", "timezone": "America/New_York"}
ACCOUNTS = {"kr": dict(PROFILE), "en": dict(PROFILE)}
QUOTAS = {
    a: {"posts_used": 0, "posts_total": 250, "replies_used": 0, "replies_total": 1000}
    for a in ("kr", "en")
}
DAYS = {"kr": 60.0, "en": 60.0}


def run(draft, accounts=ACCOUNTS, quotas=QUOTAS, days=DAYS, posted=None):
    return checks.check_draft(draft, accounts, quotas, days, posted or {})


def with_post(draft, index, **changes):
    posts = list(draft.posts)
    posts[index] = posts[index]._replace(**changes)
    return draft._replace(posts=posts)


def messages(issues, level):
    return [i.message for i in issues if i.level == level]


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.draft = drafts.load_draft(FIXTURE)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.legacy = os.path.join(self.tmp.name, "legacy")
        p = mock.patch.dict(os.environ, {"THREADS_MULTIPOST_LEGACY_HOME": self.legacy})
        p.start()
        self.addCleanup(p.stop)

    def media_file(self, name):
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb") as f:
            f.write(b"x")
        return path

    def test_clean_draft_no_issues(self):
        self.assertEqual(run(self.draft), [])

    def test_blocking_issues(self):
        base = self.draft
        d = base._replace(posts=[
            base.posts[0]._replace(alias="xx"),
            base.posts[0],
            base.posts[0]._replace(media_type="VIDEO", media_path="/nope.mp4", ai=True),
        ])
        issues = run(d)
        errs = " | ".join(messages(issues, "error"))
        self.assertIn("not registered", errs)
        self.assertIn("appears twice", errs)
        self.assertIn("/nope.mp4", errs)
        self.assertTrue(checks.has_errors(issues))

    def test_missing_profile_is_error(self):
        accounts = {"kr": {}, "en": dict(PROFILE)}
        issues = run(self.draft, accounts=accounts)
        errs = messages(issues, "error")
        self.assertEqual(len(errs), 1)
        self.assertIn("Set language/country/timezone first: account set kr --lang", errs[0])
        self.assertEqual([i.alias for i in issues if i.level == "error"], ["kr"])

    def test_unregistered_alias_does_not_crash(self):
        d = with_post(self.draft, 0, alias="xx")
        issues = run(d)
        self.assertTrue(any("not registered" in i.message for i in issues))

    def test_text_501_chars_errors(self):
        d = with_post(self.draft, 0, text="가" * 501)
        errs = messages(run(d), "error")
        self.assertTrue(any("501" in m for m in errs))
        self.assertEqual(messages(run(with_post(self.draft, 0, text="가" * 500)), "error"), [])

    def test_reply_501_chars_errors(self):
        d = with_post(self.draft, 0, replies=["가" * 501])
        self.assertTrue(any("501" in m for m in messages(run(d), "error")))

    def test_six_links_errors(self):
        link = " https://a.example/x"
        d6 = with_post(self.draft, 0, text="글" + link * 6)
        d5 = with_post(self.draft, 0, text="글" + link * 5)
        self.assertTrue(checks.has_errors(run(d6)))
        self.assertEqual(run(d5), [])

    def test_six_links_in_reply_errors(self):
        d = with_post(self.draft, 0, replies=["http://a.example " * 6])
        self.assertTrue(checks.has_errors(run(d)))

    def test_empty_text_without_media_errors(self):
        d = with_post(self.draft, 0, text="  ")
        self.assertTrue(checks.has_errors(run(d)))

    def test_quota_and_token_warnings(self):
        quotas = dict(QUOTAS)
        quotas["kr"] = dict(QUOTAS["kr"], replies_used=999)
        issues = run(self.draft, quotas=quotas)
        self.assertTrue(any("Reply" in m for m in messages(issues, "error")))
        issues = run(self.draft, days={"kr": 3.0, "en": 60.0})
        self.assertEqual(messages(issues, "error"), [])
        self.assertEqual(len(messages(issues, "warn")), 1)

    def test_post_quota_exhausted_errors(self):
        quotas = dict(QUOTAS)
        quotas["kr"] = dict(QUOTAS["kr"], posts_used=250)
        self.assertTrue(checks.has_errors(run(self.draft, quotas=quotas)))

    def test_expired_token_errors(self):
        issues = run(self.draft, days={"kr": 0.0, "en": 60.0})
        self.assertTrue(checks.has_errors(issues))

    def test_media_without_ai_warns(self):
        d = with_post(self.draft, 0, media_type="IMAGE", media_path=self.media_file("a.png"), ai=False)
        issues = run(d)
        self.assertEqual(messages(issues, "error"), [])
        self.assertTrue(any("AI label is off" in m for m in messages(issues, "warn")))

    def test_media_extension_must_match_type(self):
        ok = (("VIDEO", "a.mp4"), ("VIDEO", "a.MOV"), ("IMAGE", "a.jpg"), ("IMAGE", "a.jpeg"), ("IMAGE", "a.png"))
        bad = (("VIDEO", "a.jpg"), ("IMAGE", "a.mp4"), ("IMAGE", "a.gif"), ("VIDEO", "a.json"))
        for kind, name in ok:
            d = with_post(self.draft, 0, media_type=kind, media_path=self.media_file(name), ai=True)
            self.assertEqual(messages(run(d), "error"), [], name)
        for kind, name in bad:
            d = with_post(self.draft, 0, media_type=kind, media_path=self.media_file(name), ai=True)
            errs = messages(run(d), "error")
            self.assertEqual(len(errs), 1, name)
            self.assertIn("files must be", errs[0])

    def test_url_media_checks_type_only(self):
        d = with_post(self.draft, 0, media_type="VIDEO", media_url="https://cdn.example/stream", ai=True)
        self.assertEqual(messages(run(d), "error"), [])
        d = with_post(self.draft, 0, text="", media_type="VIDEO", media_url="https://cdn.example/stream", ai=False)
        issues = run(d)
        self.assertEqual(messages(issues, "error"), [])
        self.assertTrue(any("AI label is off" in m for m in messages(issues, "warn")))

    def test_media_under_config_dir_errors(self):
        path = self.media_file("a.png")
        d = with_post(self.draft, 0, media_type="IMAGE", media_path=path, ai=True)
        with mock.patch.object(config, "CONF_DIR", self.tmp.name):
            errs = messages(run(d), "error")
        self.assertEqual(len(errs), 1)
        self.assertIn("inside the config folder", errs[0])

    def test_media_under_legacy_dir_errors(self):
        os.makedirs(self.legacy)
        path = os.path.join(self.legacy, "a.png")
        with open(path, "wb") as f:
            f.write(b"x")
        d = with_post(self.draft, 0, media_type="IMAGE", media_path=path, ai=True)
        errs = messages(run(d), "error")
        self.assertEqual(len(errs), 1)
        self.assertIn("inside the legacy config folder", errs[0])

    def test_posted_alias_only_warns(self):
        d = with_post(self.draft, 0, text="가" * 501, alias="kr")
        issues = run(d, quotas={"en": QUOTAS["en"]}, days={"kr": 0.0, "en": 60.0},
                     posted={"kr": {"post_id": "1"}})
        self.assertFalse(checks.has_errors(issues))
        self.assertEqual([(i.alias, i.message) for i in issues], [("kr", "Already posted, skipped")])
        issues = run(self.draft, posted={"kr": {"status": "posted", "post_id": "1"}})
        self.assertEqual([(i.alias, i.message) for i in issues], [("kr", "Already posted, skipped")])

    def test_publishing_record_errors(self):
        issues = run(self.draft, posted={"kr": {"status": "publishing", "container_id": "c1"}})
        self.assertEqual(messages(issues, "error"), ["Unclear whether this was posted. Check the profile before running again."])


if __name__ == "__main__":
    unittest.main()
