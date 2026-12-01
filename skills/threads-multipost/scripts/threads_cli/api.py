import http.client
import json
import time
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from threads_cli.config import register_secret, scrub

GRAPH = "https://graph.threads.net"


class ApiError(Exception):
    def __init__(self, message: str = "", network: bool = False):
        super().__init__(message)
        self.network = network


def call(method: str, path: str, params: dict, versioned: bool = True) -> dict:
    register_secret(params.get("access_token"))
    register_secret(params.get("client_secret"))
    url = GRAPH + ("/v1.0" if versioned else "") + path
    data = urlencode(params)
    if method == "GET":
        req = Request(url + "?" + data, method="GET")
    else:
        req = Request(url, data=data.encode(), method="POST")
    try:
        with urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except HTTPError as e:
        body = e.read().decode(errors="replace")
        raise ApiError(scrub("HTTP %s %s: %s" % (e.code, path, body)))
    except URLError as e:
        raise ApiError(scrub("Connection failed %s: %s" % (path, e.reason)), network=True)
    except (OSError, http.client.HTTPException) as e:
        raise ApiError(scrub("Connection failed %s: %s" % (path, e)), network=True)
    except ValueError:
        raise ApiError("Response is not valid JSON: %s" % path)


def _id(resp: dict, path: str) -> str:
    if not isinstance(resp, dict) or not resp.get("id"):
        raise ApiError("Response has no id: %s" % path)
    return resp["id"]


def create_container(acct: dict, text: str, media_type: str = "TEXT", media_url: Optional[str] = None,
                     reply_to: Optional[str] = None, ai: bool = False) -> str:
    p = {"media_type": media_type, "text": text, "access_token": acct["token"]}
    if media_type == "VIDEO":
        p["video_url"] = media_url
    elif media_type == "IMAGE":
        p["image_url"] = media_url
    if reply_to:
        p["reply_to_id"] = reply_to
    if ai:
        p["is_made_with_ai"] = "true"
    return _id(call("POST", "/%s/threads" % acct["user_id"], p), "/threads")


def wait_finished(acct: dict, container_id: str, interval: float = 3.0, tries: int = 100) -> None:
    for _ in range(tries):
        r = call("GET", "/" + container_id, {"fields": "status,error_message", "access_token": acct["token"]})
        status = r.get("status")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise ApiError("Container %s: %s" % (status, r.get("error_message", "")))
        time.sleep(interval)
    raise ApiError("Timed out waiting for container")


def publish(acct: dict, container_id: str) -> str:
    return _id(call("POST", "/%s/threads_publish" % acct["user_id"],
                    {"creation_id": container_id, "access_token": acct["token"]}), "/threads_publish")


def permalink(acct: dict, media_id: str) -> str:
    return call("GET", "/" + media_id, {"fields": "permalink", "access_token": acct["token"]}).get("permalink")


def quota(acct: dict) -> dict:
    resp = call("GET", "/me/threads_publishing_limit",
                {"fields": "quota_usage,config,reply_quota_usage,reply_config", "access_token": acct["token"]})
    try:
        r = resp["data"][0]
        return {"posts_used": r["quota_usage"], "posts_total": r["config"]["quota_total"],
                "replies_used": r["reply_quota_usage"], "replies_total": r["reply_config"]["quota_total"]}
    except (KeyError, IndexError, TypeError):
        raise ApiError("Unexpected quota response format")


def post_text_or_media(acct: dict, text: str, media_type: str = "TEXT", media_url: Optional[str] = None,
                       reply_to: Optional[str] = None, ai: bool = False) -> str:
    cid = create_container(acct, text, media_type, media_url, reply_to, ai)
    wait_finished(acct, cid)
    return publish(acct, cid)
