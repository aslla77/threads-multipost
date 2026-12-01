import io
import json
import socket
import unittest
from unittest import mock
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs

from threads_cli import api

ACCT = {"user_id": "42", "token": "SECRETTOKEN999"}


class FakeResp:
    def __init__(self, payload):
        self._b = json.dumps(payload).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def seq(*payloads):
    it = iter(payloads)
    return mock.patch("threads_cli.api.urlopen", side_effect=lambda req, timeout=None: FakeResp(next(it)))


class ApiTest(unittest.TestCase):
    def test_create_container_video_params(self):
        with seq({"id": "c1"}) as m:
            cid = api.create_container(ACCT, "hi", "VIDEO", "https://x/v.mp4", ai=True)
        self.assertEqual(cid, "c1")
        req = m.call_args[0][0]
        self.assertEqual(req.get_method(), "POST")
        self.assertTrue(req.full_url.endswith("/v1.0/42/threads"))
        body = parse_qs(req.data.decode())
        self.assertEqual(body["media_type"], ["VIDEO"])
        self.assertEqual(body["video_url"], ["https://x/v.mp4"])
        self.assertEqual(body["is_made_with_ai"], ["true"])
        self.assertEqual(body["access_token"], ["SECRETTOKEN999"])

    def test_image_uses_image_url(self):
        with seq({"id": "c1"}) as m:
            api.create_container(ACCT, "hi", "IMAGE", "https://x/i.jpg")
        self.assertEqual(parse_qs(m.call_args[0][0].data.decode())["image_url"], ["https://x/i.jpg"])

    def test_reply_has_reply_to_id(self):
        with seq({"id": "c1"}) as m:
            api.create_container(ACCT, "hi", reply_to="123")
        self.assertEqual(parse_qs(m.call_args[0][0].data.decode())["reply_to_id"], ["123"])

    def test_wait_finished_raises_on_error(self):
        with seq({"status": "IN_PROGRESS"}, {"status": "ERROR", "error_message": "bad"}):
            with self.assertRaises(api.ApiError):
                api.wait_finished(ACCT, "c1", interval=0)

    def test_wait_finished_timeout(self):
        with seq({"status": "IN_PROGRESS"}, {"status": "IN_PROGRESS"}):
            with self.assertRaises(api.ApiError):
                api.wait_finished(ACCT, "c1", interval=0, tries=2)

    def test_error_body_is_scrubbed(self):
        err = HTTPError("u", 400, "bad", {}, io.BytesIO(b'{"error":"token SECRETTOKEN999 invalid"}'))
        with mock.patch("threads_cli.api.urlopen", side_effect=err):
            with self.assertRaises(api.ApiError) as cm:
                api.call("GET", "/me", {"access_token": "SECRETTOKEN999"})
        self.assertNotIn("SECRETTOKEN999", str(cm.exception))
        self.assertIn("***", str(cm.exception))

    def test_url_error_becomes_api_error(self):
        with mock.patch("threads_cli.api.urlopen", side_effect=URLError("down")):
            with self.assertRaises(api.ApiError):
                api.call("GET", "/me", {})

    def test_socket_timeout_becomes_api_error(self):
        with mock.patch("threads_cli.api.urlopen", side_effect=socket.timeout("timed out")):
            with self.assertRaises(api.ApiError):
                api.call("GET", "/me", {})

    def test_non_json_body_becomes_api_error(self):
        class Bad(FakeResp):
            def read(self):
                return b"<html>"
        with mock.patch("threads_cli.api.urlopen", side_effect=lambda req, timeout=None: Bad({})):
            with self.assertRaises(api.ApiError):
                api.call("GET", "/me", {})

    def test_missing_id_becomes_api_error(self):
        with seq({}):
            with self.assertRaises(api.ApiError):
                api.create_container(ACCT, "x")

    def test_get_uses_query_string_and_unversioned(self):
        with seq({}) as m:
            api.call("GET", "/refresh_access_token", {"a": "1"}, versioned=False)
        req = m.call_args[0][0]
        self.assertEqual(req.full_url, "https://graph.threads.net/refresh_access_token?a=1")
        self.assertIsNone(req.data)

    def test_quota_parses(self):
        resp = {"data": [{"quota_usage": 0, "config": {"quota_total": 250, "quota_duration": 86400},
                          "reply_quota_usage": 0, "reply_config": {"quota_total": 1000, "quota_duration": 86400}}]}
        with seq(resp):
            self.assertEqual(api.quota(ACCT), {"posts_used": 0, "posts_total": 250,
                                               "replies_used": 0, "replies_total": 1000})

    def test_quota_malformed_becomes_api_error(self):
        for resp in ({}, {"data": []}, {"data": [{}]}, {"data": [{"quota_usage": 0, "config": None}]}, {"data": "x"}):
            with seq(resp):
                with self.assertRaises(api.ApiError):
                    api.quota(ACCT)

    def test_publish_and_permalink(self):
        with seq({"id": "m1"}) as m:
            self.assertEqual(api.publish(ACCT, "c1"), "m1")
        self.assertTrue(m.call_args[0][0].full_url.endswith("/v1.0/42/threads_publish"))
        with seq({"permalink": "https://threads.net/p/x"}):
            self.assertEqual(api.permalink(ACCT, "m1"), "https://threads.net/p/x")

    def test_post_text_or_media_chains(self):
        with seq({"id": "c1"}, {"status": "FINISHED"}, {"id": "m1"}) as m:
            with mock.patch("threads_cli.api.time.sleep"):
                self.assertEqual(api.post_text_or_media(ACCT, "hi"), "m1")
        self.assertEqual(m.call_count, 3)


if __name__ == "__main__":
    unittest.main()
