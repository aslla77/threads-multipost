import contextlib
import hashlib
import importlib
import json
import os
import shlex
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

import io
from contextlib import redirect_stdout

from threads_cli import api, auth, cli, config, connect, drafts, localpage, publish

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "draft_sample.json")
QUOTA = {"posts_used": 1, "posts_total": 250, "replies_used": 0, "replies_total": 1000}


PROFILE = {"lang": "en", "country": "US", "timezone": "America/New_York"}


class _Entered:
    def __init__(self, stack, fake):
        self.stack, self.fake = stack, fake

    def __enter__(self):
        return self.fake

    def __exit__(self, *exc):
        return self.stack.__exit__(*exc)


class ConnectTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = mock.patch.dict(os.environ, {"THREADS_MULTIPOST_HOME": self.tmp})
        patcher.start()
        self.addCleanup(patcher.stop)
        importlib.reload(config)
        self.addCleanup(importlib.reload, config)
        config.save({"active": "zh", "accounts": {"zh": {"username": "z", "token": "ZT"}}})


class SaveTokenTest(ConnectTestBase):
    def test_save_token_keeps_active(self):
        with mock.patch.object(api, "call", return_value={"id": "1", "username": "u"}):
            msg = connect.save_token("en", "123456", "T")
        data = config.load()
        self.assertEqual(data["active"], "zh")
        self.assertEqual(data["accounts"]["en"]["username"], "u")
        self.assertIn("Connected: @u", msg)

    def test_secret_exchanges_token(self):
        calls = []

        def fake(method, path, params, versioned=True):
            calls.append((path, versioned))
            if path == "/access_token":
                return {"access_token": "LONG", "expires_in": 86400 * 30}
            return {"id": "2", "username": "v"}

        with mock.patch.object(api, "call", side_effect=fake):
            msg = connect.save_token("jp", "1", "SHORT", "SEC")
        self.assertEqual(calls[0], ("/access_token", False))
        acct = config.load()["accounts"]["jp"]
        self.assertEqual(acct["token"], "LONG")
        self.assertNotIn("app_secret", acct)
        with open(config.accounts_path(), encoding="utf-8") as f:
            self.assertNotIn("SEC", f.read())
        self.assertNotIn("LONG", msg)


class ServeTest(ConnectTestBase):
    def test_server_routes_and_headers(self):
        srv_holder = {}
        real = localpage.http.server.HTTPServer

        def capture(addr, handler):
            srv_holder["srv"] = real(addr, handler)
            return srv_holder["srv"]

        with mock.patch.object(localpage.http.server, "HTTPServer", side_effect=capture), \
                mock.patch("builtins.print"):
            t = threading.Thread(target=connect.serve, kwargs={"open_browser": False}, daemon=True)
            t.start()
            for _ in range(100):
                if "srv" in srv_holder:
                    break
                threading.Event().wait(0.02)
            srv = srv_holder["srv"]
            self.assertEqual(srv.server_address[0], "127.0.0.1")
            base = "http://127.0.0.1:%d" % srv.server_port
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(base + "/nope")
            self.assertEqual(cm.exception.code, 404)
            srv.shutdown()
            t.join(2)


class CliTest(ConnectTestBase):
    def setUp(self):
        super().setUp()
        config.save({"active": "kr", "accounts": {
            "kr": dict(PROFILE, username="krname", user_id="11", token="T1", issued_at=1, expires_at=9e12),
            "en": dict(PROFILE, username="enname", user_id="22", token="T2", issued_at=1, expires_at=9e12)}})
        for target, kw in ((auth, {"ensure_fresh": lambda a: (config.load()["accounts"][a], None)}),
                           (api, {"quota": lambda acct: QUOTA})):
            for name, fn in kw.items():
                p = mock.patch.object(target, name, side_effect=fn)
                p.start()
                self.addCleanup(p.stop)
        pub = mock.patch.object(cli.publish, "publish_draft", return_value=publish.Result({}, []))
        self.publish = pub.start()
        self.addCleanup(pub.stop)

    def run_main(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(argv)
        return code, buf.getvalue()

    def draft_copy(self, alias_map=None):
        with open(FIXTURE, encoding="utf-8") as f:
            text = f.read()
        for old, new in (alias_map or {}).items():
            text = text.replace('"alias": "%s"' % old, '"alias": "%s"' % new)
        path = os.path.join(self.tmp, "d.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def previewed_copy(self):
        path = self.draft_copy()
        self.assertEqual(self.run_main(["preview", path, "--no-open"])[0], 0)
        return path

    def write_posted(self, path, data):
        with open(path + ".posted.json", "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_post_without_confirm_posts_nothing(self):
        code, out = self.run_main(["post", FIXTURE])
        self.assertEqual(code, 0)
        self.publish.assert_not_called()
        self.assertIn("Not posted: --confirm was not given.", out)

    def test_post_with_errors_refuses(self):
        path = self.draft_copy({"en": "xx"})
        code, out = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 2)
        self.publish.assert_not_called()
        self.assertIn("Cannot post", out)

    def test_post_confirm_publishes(self):
        path = self.previewed_copy()
        self.assertTrue(os.path.exists(path + ".previewed"))
        code, out = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 0)
        self.assertNotIn("after the last preview", out)
        self.publish.assert_called_once()

    def test_post_confirm_without_preview_refuses(self):
        path = self.draft_copy()
        code, out = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 2)
        self.publish.assert_not_called()
        self.assertIn(cli.STALE_PREVIEW, out)

    def test_post_confirm_after_edit_refuses(self):
        path = self.previewed_copy()
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n")
        code, out = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 2)
        self.publish.assert_not_called()
        self.assertIn(cli.STALE_PREVIEW, out)

    def test_post_confirm_after_media_url_change_refuses(self):
        path = self.draft_copy()
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["posts"][0]["media"] = {"type": "IMAGE", "url": "https://cdn.example/a.png"}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertEqual(self.run_main(["preview", path, "--no-open"])[0], 0)
        data["posts"][0]["media"]["url"] = "https://cdn.example/other.png"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        code, out = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 2)
        self.publish.assert_not_called()
        self.assertIn(cli.STALE_PREVIEW, out)

    def media_draft(self):
        path = self.draft_copy()
        media_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_dir, True)
        img = os.path.join(media_dir, "photo.png")
        with open(img, "wb") as f:
            f.write(b"first image bytes")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for post in data["posts"]:
            post["media"] = {"type": "IMAGE", "path": img}
            post["ai"] = True
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return path, img

    def test_post_confirm_after_media_overwrite_refuses(self):
        path, img = self.media_draft()
        self.assertEqual(self.run_main(["preview", path, "--no-open"])[0], 0)
        with open(img, "wb") as f:
            f.write(b"other image bytes")
        code, out = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 2)
        self.publish.assert_not_called()
        self.assertIn(cli.STALE_PREVIEW, out)

    def test_post_confirm_with_same_media_publishes(self):
        path, _ = self.media_draft()
        self.assertEqual(self.run_main(["preview", path, "--no-open"])[0], 0)
        code, _ = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 0)
        self.publish.assert_called_once()

    def test_preview_shows_media_size_and_hash(self):
        path, img = self.media_draft()
        self.run_main(["preview", path, "--no-open"])
        with open(path + ".preview.html", encoding="utf-8") as f:
            body = f.read()
        digest = hashlib.sha256(b"first image bytes").hexdigest()
        self.assertIn("photo.png (17 B, sha256 %s)" % digest[:8], body)

    def test_post_confirm_after_account_change_refuses(self):
        path = self.previewed_copy()
        data = config.load()
        data["accounts"]["en"]["user_id"] = "99"
        data["accounts"]["en"]["username"] = "someoneelse"
        config.save(data)
        code, out = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 2)
        self.publish.assert_not_called()
        self.assertIn(cli.STALE_PREVIEW, out)

    def test_post_publishes_the_previewed_bytes(self):
        path = self.previewed_copy()
        code, _ = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 0)
        draft = self.publish.call_args[0][0]
        with open(path, "rb") as f:
            self.assertEqual(draft.raw, f.read())

    def test_post_media_changed_during_staging_exit_2(self):
        path = self.previewed_copy()
        self.publish.side_effect = publish.StaleMedia()
        code, out = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 2)
        self.assertTrue(out.strip().endswith(cli.STALE_PREVIEW))
        self.assertIsNotNone(self.publish.call_args[1]["verify"])

    def test_post_dry_run_without_preview_only_warns(self):
        code, out = self.run_main(["post", self.draft_copy()])
        self.assertEqual(code, 0)
        self.assertIn("Warning: " + cli.STALE_PREVIEW, out)
        self.assertIn("Not posted: --confirm was not given.", out)

    def test_post_failures_exit_3(self):
        path = self.previewed_copy()
        self.publish.return_value = publish.Result({"en": {}}, ["[kr] Failed: x"])
        code, _ = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 3)

    def test_all_posted_nothing_to_post(self):
        path = self.previewed_copy()
        self.write_posted(path, {"kr": {"post_id": "1"}, "en": {"status": "posted", "post_id": "2"}})
        for argv in (["preview", path, "--no-open"], ["post", path, "--confirm"], ["post", path]):
            code, out = self.run_main(argv)
            self.assertEqual(code, 0)
            self.assertTrue(out.strip().endswith("Already posted to every account, nothing to post"), out)
            self.assertNotIn("Ready to post", out)
        self.publish.assert_not_called()

    def test_publishing_record_blocks_post(self):
        path = self.previewed_copy()
        self.write_posted(path, {"kr": {"status": "publishing", "container_id": "c1"}})
        code, out = self.run_main(["post", path, "--confirm"])
        self.assertEqual(code, 2)
        self.assertIn("Unclear whether this was posted", out)
        self.publish.assert_not_called()

    def test_corrupt_posted_one_line_exit_1(self):
        path = self.draft_copy()
        with open(path + ".posted.json", "w", encoding="utf-8") as f:
            f.write("{broken")
        code, out = self.run_main(["post", path])
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", out)
        self.assertEqual(len(out.strip().splitlines()), 1)

    def test_os_error_one_line_exit_1(self):
        with mock.patch.object(cli.approval, "mark_previewed", side_effect=PermissionError(13, "denied")):
            code, out = self.run_main(["preview", self.draft_copy(), "--no-open"])
        self.assertEqual(code, 1)
        self.assertIn("denied", out.strip().splitlines()[-1])

    def test_quota_failure_does_not_crash(self):
        with mock.patch.object(api, "quota", side_effect=api.ApiError("boom")):
            code, out = self.run_main(["post", FIXTURE])
        self.assertEqual(code, 0)
        self.assertIn("Quota lookup failed", out)

    def test_preview_writes_file_and_reports(self):
        path = self.draft_copy()
        code, out = self.run_main(["preview", path, "--no-open"])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(path + ".preview.html"))
        self.assertTrue(out.strip().endswith("Ready to post"))

    def test_preview_errors_exit_2(self):
        path = self.draft_copy({"en": "xx"})
        code, out = self.run_main(["preview", path, "--no-open"])
        self.assertEqual(code, 2)
        self.assertTrue(out.strip().endswith("Cannot post: 1 error(s)"))

    def test_accounts_marks_active(self):
        code, out = self.run_main(["accounts"])
        self.assertEqual(code, 0)
        self.assertIn("* kr @krname", out)
        self.assertIn("  en @enname", out)

    def test_accounts_shows_profile_source_and_targets(self):
        data = config.load()
        data["accounts"]["kr"].update(lang="ko", country="KR", timezone="Asia/Seoul", source=True)
        del data["accounts"]["en"]["lang"]
        data["default_targets"] = ["kr", "en"]
        config.save(data)
        code, out = self.run_main(["accounts"])
        self.assertIn("ko/KR/Asia/Seoul", out)
        self.assertIn("source", out)
        self.assertIn("profile missing", out)
        self.assertTrue(out.strip().endswith("Default targets: kr en"))

    def test_accounts_empty_state(self):
        config.save({"active": None, "accounts": {}})
        code, out = self.run_main(["accounts"])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "No accounts connected. Run: guide")

    def test_use_changes_active(self):
        code, out = self.run_main(["use", "en"])
        self.assertEqual(code, 0)
        self.assertEqual(config.load()["active"], "en")
        self.assertIn("Active account: @enname", out)

    def test_unknown_alias_one_line_error(self):
        code, out = self.run_main(["use", "xx"])
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", out)
        self.assertEqual(len(out.strip().splitlines()), 1)

    def test_reply_prints_permalink(self):
        with mock.patch.object(cli.publish, "reply_again", return_value="R1") as ra, \
                mock.patch.object(api, "permalink", return_value="https://t/r"):
            code, out = self.run_main(["reply", "kr", "P1", "--text", "hi", "--confirm"])
        self.assertEqual(code, 0)
        ra.assert_called_once()
        self.assertEqual(ra.call_args[0][1:], ("P1", "hi"))
        self.assertIn("https://t/r", out)

    def test_reply_permalink_failure_still_reports(self):
        with mock.patch.object(cli.publish, "reply_again", return_value="R1"), \
                mock.patch.object(api, "permalink", side_effect=api.ApiError("x")):
            code, out = self.run_main(["reply", "kr", "P1", "--text", "hi", "--confirm"])
        self.assertEqual(code, 0)
        self.assertIn("Reply posted: R1 (permalink lookup failed)", out)

    def test_reply_with_draft_updates_record(self):
        path = self.draft_copy()
        reply2 = drafts.load_draft(path).posts[0].replies[1]
        self.write_posted(path, {"kr": {"status": "posted", "post_id": "P1", "permalink": "",
                                        "replies": ["R0"], "failed_replies": [2]}})
        with self.reply_api() as fake:
            code, out = self.run_main(["reply", "kr", "P1", "--text", reply2, "--draft", path, "--index", "2", "--confirm"])
        self.assertEqual(code, 0)
        self.assertIn("Posted record updated", out)
        self.assertEqual(fake["create_container"].call_args[1]["reply_to"], "P1")
        with open(path + ".posted.json", encoding="utf-8") as f:
            rec = json.load(f)["kr"]
        self.assertEqual(rec["replies"], ["R0", "R1"])
        self.assertEqual(rec["failed_replies"], [])
        self.assertNotIn("publishing_replies", rec)
        self.assertFalse(os.path.exists(path + ".lock"))

    def test_reply_without_confirm_posts_nothing(self):
        with mock.patch.object(cli.publish, "reply_again") as ra, mock.patch.object(auth, "ensure_fresh") as fresh:
            code, out = self.run_main(["reply", "kr", "P1", "--text", "hello\nthere"])
        self.assertEqual(code, 0)
        ra.assert_not_called()
        fresh.assert_not_called()
        self.assertIn("[kr] reply to P1, 11 chars:\nhello\nthere\n", out)
        self.assertTrue(out.strip().endswith("Not posted: --confirm was not given."))

    def failed_reply_setup(self, failed):
        path = self.draft_copy()
        reply2 = drafts.load_draft(path).posts[0].replies[1]
        self.write_posted(path, {"kr": {"status": "posted", "post_id": "P1", "permalink": "",
                                        "replies": ["R0"], "failed_replies": failed}})
        return path, reply2

    def test_reply_with_draft_refuses_mismatch_before_posting(self):
        path, reply2 = self.failed_reply_setup([2])
        for argv in (["kr", "P1", "--text", "other", "--index", "2"],
                     ["kr", "P9", "--text", reply2, "--index", "2"],
                     ["en", "P1", "--text", reply2, "--index", "2"]):
            with mock.patch.object(cli.publish, "reply_again") as ra:
                code, out = self.run_main(["reply"] + argv + ["--draft", path, "--confirm"])
            self.assertEqual(code, 2, argv)
            ra.assert_not_called()
            self.assertIn("Reply refused", out)
            self.assertIn("Not posted.", out)

    def test_reply_twice_refuses_second_run(self):
        path, reply2 = self.failed_reply_setup([2])
        argv = ["reply", "kr", "P1", "--text", reply2, "--draft", path, "--index", "2", "--confirm"]
        with self.reply_api() as fake:
            self.assertEqual(self.run_main(argv)[0], 0)
            code, out = self.run_main(argv)
        self.assertEqual(code, 2)
        self.assertEqual(fake["publish"].call_count, 1)
        self.assertIn("not marked as failed", out)

    def test_reply_hint_runs_as_printed(self):
        path, reply2 = self.failed_reply_setup([2])
        hint = publish.reply_hint(drafts.load_draft(path), "kr", "P1", 2, reply2)
        argv = shlex.split(hint)[2:]
        self.assertEqual(argv[-1], "--confirm")
        with self.reply_api() as fake:
            code, out = self.run_main(argv)
        self.assertEqual(code, 0)
        fake["publish"].assert_called_once()
        self.assertIn("Posted record updated", out)

    def reply_api(self, publish_effect=None, create_effect=None):
        stack = contextlib.ExitStack()
        fake = {}
        for name, kw in (("create_container", {"return_value": "C1", "side_effect": create_effect}),
                         ("wait_finished", {}),
                         ("publish", {"return_value": "R1", "side_effect": publish_effect}),
                         ("permalink", {"return_value": "https://t/r"})):
            fake[name] = stack.enter_context(mock.patch.object(api, name, **kw))
        stack.enter_context(mock.patch.object(cli.publish, "reply_again", side_effect=AssertionError))
        return _Entered(stack, fake)

    def posted_record(self, path):
        with open(path + ".posted.json", encoding="utf-8") as f:
            return json.load(f)["kr"]

    def test_reply_uncertain_publish_blocks_rerun(self):
        path, reply2 = self.failed_reply_setup([2])
        argv = ["reply", "kr", "P1", "--text", reply2, "--draft", path, "--index", "2", "--confirm"]
        with self.reply_api(publish_effect=api.ApiError("connection reset")):
            code, out = self.run_main(argv)
        self.assertEqual(code, 3)
        self.assertIn("[kr] Reply 2: Unclear whether this was posted. Check the profile before running again.", out)
        self.assertEqual(self.posted_record(path)["publishing_replies"], [2])
        with self.reply_api() as fake:
            code, out = self.run_main(argv)
        self.assertEqual(code, 2)
        fake["create_container"].assert_not_called()
        self.assertIn("Unclear whether this was posted", out)
        self.assertFalse(os.path.exists(path + ".lock"))

    def test_reply_record_failure_after_post_blocks_rerun(self):
        path, reply2 = self.failed_reply_setup([2])
        argv = ["reply", "kr", "P1", "--text", reply2, "--draft", path, "--index", "2", "--confirm"]
        with self.reply_api(), mock.patch.object(cli.publish, "record_reply", side_effect=OSError("disk full")):
            code, out = self.run_main(argv)
        self.assertEqual(code, 0)
        self.assertIn("already posted (reply id R1), do not run again", out)
        rec = self.posted_record(path)
        self.assertEqual((rec["failed_replies"], rec["publishing_replies"]), ([2], [2]))
        with self.reply_api() as fake:
            code, out = self.run_main(argv)
        self.assertEqual(code, 2)
        fake["publish"].assert_not_called()
        self.assertIn("Unclear whether this was posted", out)

    def test_reply_certain_failure_allows_retry(self):
        path, reply2 = self.failed_reply_setup([2])
        argv = ["reply", "kr", "P1", "--text", reply2, "--draft", path, "--index", "2", "--confirm"]
        with self.reply_api(create_effect=api.ApiError("rejected")) as fake:
            code, _ = self.run_main(argv)
        self.assertEqual(code, 1)
        fake["publish"].assert_not_called()
        self.assertNotIn("publishing_replies", self.posted_record(path))
        with self.reply_api():
            self.assertEqual(self.run_main(argv)[0], 0)

    def test_reply_respects_draft_lock(self):
        path, reply2 = self.failed_reply_setup([2])
        with open(path + ".lock", "w") as f:
            f.write("1")
        with self.reply_api() as fake:
            code, out = self.run_main(["reply", "kr", "P1", "--text", reply2, "--draft", path, "--index", "2", "--confirm"])
        self.assertEqual(code, 2)
        fake["create_container"].assert_not_called()
        self.assertIn("Another run is already posting", out)
        self.assertTrue(os.path.exists(path + ".lock"))

    def test_reply_draft_without_index_refuses(self):
        with mock.patch.object(cli.publish, "reply_again") as ra:
            code, _ = self.run_main(["reply", "kr", "P1", "--text", "hi", "--draft", self.draft_copy()])
        self.assertEqual(code, 1)
        ra.assert_not_called()

    def test_api_error_exit_1(self):
        with mock.patch.object(cli.publish, "reply_again", side_effect=api.ApiError("failed")):
            code, out = self.run_main(["reply", "kr", "P1", "--text", "hi", "--confirm"])
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", out)


    def test_reply_hint_points_to_entry(self):
        self.assertTrue(os.path.isfile(publish.CLI_PATH))
        self.assertEqual(os.path.basename(publish.CLI_PATH), "threads_multipost.py")

    def test_reply_hint_quotes_alias(self):
        draft = drafts.load_draft(self.draft_copy())
        hint = publish.reply_hint(draft, "a;b c", "P1;rm -rf x", 1, "hi")
        args = shlex.split(hint)
        self.assertEqual(args[3:5], ["a;b c", "P1;rm -rf x"])


if __name__ == "__main__":
    unittest.main()
