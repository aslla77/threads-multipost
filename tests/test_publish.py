import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from threads_cli import api, approval, drafts, media, publish

ACCOUNTS = {"kr": {"name": "kr"}, "en": {"name": "en"}}


def make_draft(tmp, media_type=None, ai=False):
    posts = []
    for alias in ("kr", "en"):
        p = {"alias": alias, "text": "글 " + alias,
             "replies": ["App Store: https://a/" + alias, "Google Play: https://p/" + alias]}
        if media_type:
            p["media"] = {"type": media_type, "path": os.path.join(tmp, alias + ".mp4")}
            with open(p["media"]["path"], "wb") as f:
                f.write(b"video " + alias.encode())
        if ai:
            p["ai"] = True
        posts.append(p)
    path = os.path.join(tmp, "draft.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"title": "t", "posts": posts}, f)
    return drafts.load_draft(path)


class FakeApi:
    def __init__(self, fail_reply=None):
        self.calls = []
        self.fail_reply = fail_reply
        self.fail_original = None
        self.fail_publish = None
        self.n = 0
        self.containers = 0
        self.on_publish = None

    def _record(self, acct, text, media_type, media_url, reply_to, ai):
        self.calls.append(dict(acct=acct["name"], text=text, media_type=media_type,
                               media_url=media_url, reply_to=reply_to, ai=ai))

    def post(self, acct, text, media_type="TEXT", media_url=None, reply_to=None, ai=False):
        self._record(acct, text, media_type, media_url, reply_to, ai)
        if self.fail_reply and reply_to and (acct["name"], text) == self.fail_reply:
            raise api.ApiError("답글 거부")
        self.n += 1
        return "id%d" % self.n

    def create_container(self, acct, text, media_type="TEXT", media_url=None, reply_to=None, ai=False):
        self._record(acct, text, media_type, media_url, reply_to, ai)
        if self.fail_original == acct["name"]:
            raise api.ApiError("원글 거부")
        self.containers += 1
        return "c%d" % self.containers

    def wait_finished(self, acct, cid):
        pass

    def publish(self, acct, cid):
        if self.on_publish:
            self.on_publish(acct, cid)
        if self.fail_publish == acct["name"]:
            raise api.ApiError("응답 끊김")
        self.n += 1
        return "id%d" % self.n

    def permalink(self, acct, media_id):
        return "https://threads/%s" % media_id


class FakeTunnel:
    fail = False

    def __init__(self, paths):
        self.paths = paths
        self.urls = {p: "https://t.example/" + os.path.basename(p) for p in paths}

    def __enter__(self):
        if FakeTunnel.fail:
            raise media.MediaError("터널을 열지 못했습니다")
        return self

    exits = 0

    def __exit__(self, *a):
        FakeTunnel.exits += 1
        return False


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        FakeTunnel.fail = False
        FakeTunnel.exits = 0
        self.fake = FakeApi()
        self.out = []
        for target, repl in (
            ("threads_cli.publish.api.post_text_or_media", self.fake.post),
            ("threads_cli.publish.api.create_container", self.fake.create_container),
            ("threads_cli.publish.api.wait_finished", self.fake.wait_finished),
            ("threads_cli.publish.api.publish", self.fake.publish),
            ("threads_cli.publish.api.permalink", self.fake.permalink),
            ("threads_cli.publish.media.MediaTunnel", FakeTunnel),
            ("threads_cli.publish.media.collector_check", lambda url: "200"),
        ):
            p = mock.patch(target, repl)
            p.start()
            self.addCleanup(p.stop)

    def run_publish(self, draft):
        return publish.publish_draft(draft, ACCOUNTS, out=self.out.append)

    def run_done(self, draft):
        return self.run_publish(draft).done

    def test_posts_in_order_with_replies(self):
        draft = make_draft(self.tmp)
        result = self.run_publish(draft)
        posted = result.done
        self.assertEqual(result.failures, [])
        order = [(c["acct"], c["reply_to"]) for c in self.fake.calls]
        self.assertEqual(order, [("kr", None), ("kr", "id1"), ("kr", "id1"),
                                 ("en", None), ("en", "id4"), ("en", "id4")])
        self.assertEqual(posted["kr"]["replies"], ["id2", "id3"])
        self.assertEqual(posted["kr"]["permalink"], "https://threads/id1")
        self.assertEqual(posted["kr"]["status"], "posted")
        self.assertEqual(drafts.load_posted(draft), posted)
        self.assertFalse(os.path.exists(publish.lock_path(draft)))
        self.assertIn("[kr] Posted: https://threads/id1 (replies 2/2)", self.out)

    def test_second_run_skips_posted_aliases(self):
        draft = make_draft(self.tmp)
        self.run_publish(draft)
        before = len(self.fake.calls)
        self.out.clear()
        self.run_publish(draft)
        self.assertEqual(len(self.fake.calls), before)
        self.assertTrue(any("Already posted, skipped" in l for l in self.out))

    def test_reply_failure_keeps_post_and_reports(self):
        self.fake.fail_reply = ("kr", "Google Play: https://p/kr")
        draft = make_draft(self.tmp)
        result = self.run_publish(draft)
        posted = result.done
        self.assertEqual(len(result.failures), 1)
        self.assertEqual(posted["kr"]["post_id"], "id1")
        self.assertEqual(posted["kr"]["failed_replies"], [2])
        self.assertEqual(posted["kr"]["replies"], ["id2"])
        self.assertEqual(posted["en"]["failed_replies"], [])
        hint = [l for l in self.out if "Retry with" in l][0]
        cli_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "threads-multipost", "scripts", "threads_multipost.py")
        self.assertTrue(os.path.isfile(cli_path))
        self.assertIn("python3 %s reply kr id1 --text 'Google Play: https://p/kr' --draft %s --index 2 --confirm"
                      % (cli_path, os.path.abspath(draft.path)), hint)
        self.assertIn("[kr] Posted: https://threads/id1 (replies 1/2)", self.out)

    def test_original_failure_continues_to_next_account(self):
        self.fake.fail_original = "kr"
        draft = make_draft(self.tmp)
        result = self.run_publish(draft)
        self.assertNotIn("kr", result.done)
        self.assertIn("en", result.done)
        self.assertIn("[kr] Failed: 원글 거부", self.out)
        self.assertEqual(result.failures, ["[kr] Failed: 원글 거부"])
        self.assertNotIn("kr", drafts.load_posted(draft))

    def test_uncertain_publish_keeps_publishing_record(self):
        draft = make_draft(self.tmp)
        seen = []
        self.fake.on_publish = lambda acct, cid: seen.append(drafts.load_posted(draft).get(acct["name"]))
        self.fake.fail_publish = "kr"
        result = self.run_publish(draft)
        self.assertEqual(seen[0], {"status": "publishing", "container_id": "c1"})
        self.assertEqual(drafts.load_posted(draft)["kr"], {"status": "publishing", "container_id": "c1"})
        self.assertTrue(any(l.startswith("[kr] Unclear whether this was posted. Check the profile before running again.")
                            for l in self.out))
        self.assertNotIn("kr", result.done)
        self.assertIn("en", result.done)
        self.assertEqual(len(result.failures), 1)
        calls = len(self.fake.calls)
        self.fake.fail_publish = None
        again = self.run_publish(draft)
        self.assertEqual(len(self.fake.calls), calls)
        self.assertEqual(len(again.failures), 1)
        self.assertIn("Unclear whether this was posted", again.failures[0])

    def test_record_save_failure_before_publish_posts_nothing(self):
        draft = make_draft(self.tmp)
        with mock.patch("threads_cli.publish.drafts.save_posted", side_effect=OSError("disk full")):
            result = self.run_publish(draft)
        self.assertEqual(self.fake.n, 0)
        self.assertEqual(result.done, {})
        self.assertTrue(all("nothing posted" in f.lower() for f in result.failures))
        self.assertEqual(len(result.failures), 2)

    def test_existing_lock_posts_nothing(self):
        draft = make_draft(self.tmp)
        with open(publish.lock_path(draft), "w") as f:
            f.write("1")
        result = self.run_publish(draft)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(result.done, {})
        self.assertEqual(len(result.failures), 1)
        self.assertIn("Another run is already posting (lock file: %s)" % publish.lock_path(draft), self.out[0])
        self.assertTrue(os.path.exists(publish.lock_path(draft)))

    def test_tunnel_failure_posts_nothing(self):
        FakeTunnel.fail = True
        result = self.run_publish(make_draft(self.tmp, media_type="VIDEO"))
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(result.done, {})
        self.assertEqual(len(result.failures), 1)
        self.assertTrue(any("nothing posted to any account" in l for l in self.out))

    def test_collector_check_failure_posts_nothing(self):
        def bad(url):
            raise media.MediaError("수집기 실패")
        with mock.patch("threads_cli.publish.media.collector_check", bad):
            self.run_publish(make_draft(self.tmp, media_type="VIDEO"))
        self.assertEqual(self.fake.calls, [])
        self.assertTrue(any("nothing posted to any account" in l for l in self.out))

    def test_media_url_passed(self):
        draft = make_draft(self.tmp, media_type="VIDEO", ai=True)
        self.run_publish(draft)
        first = self.fake.calls[0]
        self.assertEqual(first["media_type"], "VIDEO")
        self.assertEqual(first["media_url"], "https://t.example/kr.mp4")
        self.assertTrue(first["ai"])
        self.assertEqual(self.fake.calls[1]["media_type"], "TEXT")

    def test_permalink_non_api_error_still_records(self):
        with mock.patch("threads_cli.publish.api.permalink", side_effect=OSError("timeout")):
            draft = make_draft(self.tmp)
            posted = self.run_done(draft)
        self.assertEqual(posted["kr"]["post_id"], "id1")
        self.assertEqual(posted["kr"]["permalink"], "")
        self.assertEqual(drafts.load_posted(draft)["kr"]["post_id"], "id1")

    def test_unregistered_alias_reported(self):
        result = publish.publish_draft(make_draft(self.tmp), {"en": ACCOUNTS["en"]}, out=self.out.append)
        self.assertIn("[kr] Account is not registered", self.out)
        self.assertEqual(list(result.done), ["en"])
        self.assertEqual(result.failures, ["[kr] Account is not registered"])

    def test_tunnel_exit_called_normally_and_on_exception(self):
        self.run_publish(make_draft(self.tmp, media_type="VIDEO"))
        self.assertEqual(FakeTunnel.exits, 1)
        self.tmp2 = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp2)
        draft = make_draft(self.tmp2, media_type="VIDEO")
        with mock.patch("threads_cli.publish.api.create_container", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.run_publish(draft)
        self.assertEqual(FakeTunnel.exits, 2)
        self.assertFalse(os.path.exists(publish.lock_path(draft)))

    def url_draft(self, specs):
        posts = []
        for alias, kind, ref in specs:
            m = {"type": "VIDEO"}
            m[kind] = os.path.join(self.tmp, ref) if kind == "path" else ref
            if kind == "path":
                with open(m[kind], "wb") as f:
                    f.write(b"video")
            posts.append({"alias": alias, "text": "t " + alias, "media": m})
        path = os.path.join(self.tmp, "u.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"posts": posts}, f)
        return drafts.load_draft(path)

    def test_url_media_no_tunnel(self):
        draft = self.url_draft([("kr", "url", "https://cdn.example/a.mp4"), ("en", "url", "https://cdn.example/b.mp4")])
        checked = []
        with mock.patch("threads_cli.publish.media.MediaTunnel", side_effect=AssertionError):
            with mock.patch("threads_cli.publish.media.collector_check", checked.append):
                result = self.run_publish(draft)
        self.assertEqual(result.failures, [])
        self.assertEqual(sorted(checked), ["https://cdn.example/a.mp4", "https://cdn.example/b.mp4"])
        urls = [c["media_url"] for c in self.fake.calls if c["media_type"] == "VIDEO"]
        self.assertEqual(urls, ["https://cdn.example/a.mp4", "https://cdn.example/b.mp4"])

    def test_mixed_url_and_path(self):
        draft = self.url_draft([("kr", "path", "kr.mp4"), ("en", "url", "https://cdn.example/b.mp4")])
        checked = []
        tunnels = []

        class Spy(FakeTunnel):
            def __init__(self, paths):
                tunnels.append(list(paths))
                super().__init__(paths)
        with mock.patch("threads_cli.publish.media.MediaTunnel", Spy):
            with mock.patch("threads_cli.publish.media.collector_check", checked.append):
                result = self.run_publish(draft)
        self.assertEqual(result.failures, [])
        self.assertEqual(len(tunnels), 1)
        self.assertEqual([os.path.basename(p) for p in tunnels[0]], ["kr.mp4"])
        self.assertFalse(os.path.realpath(tunnels[0][0]).startswith(os.path.realpath(self.tmp) + os.sep))
        self.assertEqual(sorted(checked), ["https://cdn.example/b.mp4", "https://t.example/kr.mp4"])
        urls = [c["media_url"] for c in self.fake.calls if c["media_type"] == "VIDEO"]
        self.assertEqual(urls, ["https://t.example/kr.mp4", "https://cdn.example/b.mp4"])

    def test_url_collector_failure_posts_nothing(self):
        draft = self.url_draft([("kr", "path", "kr.mp4"), ("en", "url", "https://cdn.example/b.mp4")])

        def bad(url):
            if url.startswith("https://cdn.example"):
                raise media.MediaError("collector refused")
            return "200"
        with mock.patch("threads_cli.publish.media.collector_check", bad):
            result = self.run_publish(draft)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(result.done, {})
        self.assertEqual(len(result.failures), 1)
        self.assertTrue(any("nothing posted to any account" in l for l in self.out))

    def test_tunnel_refuses_file_in_config_folder(self):
        draft = make_draft(self.tmp, media_type="VIDEO")
        with mock.patch("threads_cli.publish.checks.protected_real",
                        side_effect=lambda p: "config folder" if p.endswith("en.mp4") else None), \
                mock.patch("threads_cli.publish.media.MediaTunnel", side_effect=AssertionError):
            result = self.run_publish(draft)
        self.assertEqual(result.done, {})
        self.assertEqual(self.fake.calls, [])
        self.assertTrue(any("Media check failed" in l and "config folder" in l for l in self.out))

    def spy_tunnel(self, seen):
        class Spy(FakeTunnel):
            def __init__(self, paths):
                for p in paths:
                    with open(p, "rb") as f:
                        seen.append((p, f.read(), oct(os.stat(os.path.dirname(os.path.dirname(p))).st_mode & 0o777)))
                super().__init__(paths)
        return Spy

    def test_tunnel_serves_private_copies_and_removes_them(self):
        draft = make_draft(self.tmp, media_type="VIDEO")
        seen = []
        with mock.patch("threads_cli.publish.media.MediaTunnel", self.spy_tunnel(seen)):
            result = self.run_publish(draft)
        self.assertEqual(result.failures, [])
        self.assertEqual([(os.path.basename(p), body, mode) for p, body, mode in seen],
                         [("kr.mp4", b"video kr", "0o700"), ("en.mp4", b"video en", "0o700")])
        for p, _, _ in seen:
            self.assertNotEqual(p, os.path.join(self.tmp, os.path.basename(p)))
            self.assertFalse(os.path.exists(os.path.dirname(os.path.dirname(p))))

    def test_media_changed_after_approval_check_is_refused(self):
        draft = make_draft(self.tmp, media_type="VIDEO")
        approval.mark_previewed(draft, ACCOUNTS)
        with open(draft.posts[1].media_path, "wb") as f:
            f.write(b"swapped after the check")
        made = []
        real_mkdtemp = publish.tempfile.mkdtemp

        def mkdtemp(**kw):
            made.append(real_mkdtemp(**kw))
            return made[-1]
        with mock.patch("threads_cli.publish.tempfile.mkdtemp", side_effect=mkdtemp), \
                mock.patch("threads_cli.publish.media.MediaTunnel", side_effect=AssertionError):
            with self.assertRaises(publish.StaleMedia):
                publish.publish_draft(draft, ACCOUNTS, out=self.out.append,
                                      verify=lambda d: approval.matches_preview(draft, ACCOUNTS, d))
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(drafts.load_posted(draft), {})
        self.assertFalse(os.path.exists(made[0]))
        self.assertFalse(os.path.exists(publish.lock_path(draft)))

    def test_unchanged_media_passes_verification(self):
        draft = make_draft(self.tmp, media_type="VIDEO")
        approval.mark_previewed(draft, ACCOUNTS)
        result = publish.publish_draft(draft, ACCOUNTS, out=self.out.append,
                                       verify=lambda d: approval.matches_preview(draft, ACCOUNTS, d))
        self.assertEqual(result.failures, [])
        self.assertEqual(sorted(result.done), ["en", "kr"])

    def test_no_tunnel_without_media(self):
        with mock.patch("threads_cli.publish.media.MediaTunnel", side_effect=AssertionError):
            self.run_publish(make_draft(self.tmp))

    def test_record_reply_updates_posted(self):
        self.fake.fail_reply = ("kr", "Google Play: https://p/kr")
        draft = make_draft(self.tmp)
        self.run_publish(draft)
        msg = publish.record_reply(draft, "kr", "id1", 2, "Google Play: https://p/kr", "R9")
        self.assertIn("Posted record updated", msg)
        rec = drafts.load_posted(draft)["kr"]
        self.assertEqual(rec["replies"], ["id2", "R9"])
        self.assertEqual(rec["failed_replies"], [])

    def test_record_reply_text_mismatch_leaves_posted(self):
        self.fake.fail_reply = ("kr", "Google Play: https://p/kr")
        draft = make_draft(self.tmp)
        self.run_publish(draft)
        before = drafts.load_posted(draft)
        msg = publish.record_reply(draft, "kr", "id1", 2, "다른 글", "R9")
        self.assertIn("Posted record unchanged", msg)
        self.assertEqual(drafts.load_posted(draft), before)

    def test_reply_again(self):
        rid = publish.reply_again(ACCOUNTS["kr"], "id9", "hi")
        self.assertEqual(rid, "id1")
        self.assertEqual(self.fake.calls[0]["reply_to"], "id9")


if __name__ == "__main__":
    unittest.main()
