import json
import os
from typing import List, NamedTuple, Optional

MEDIA_TYPES = ("VIDEO", "IMAGE")
PUBLISHING = "publishing"
POSTED = "posted"


class DraftError(Exception):
    pass


class Post(NamedTuple):
    alias: str
    lang: str
    local_time: str
    text: str
    replies: List[str]
    gloss: str
    localize: str
    media_type: Optional[str]
    media_path: Optional[str]
    media_url: Optional[str]
    ai: bool


class Draft(NamedTuple):
    path: str
    title: str
    posts: List[Post]
    raw: bytes = b""


def _parse_media_url(value, n: int) -> str:
    url = value.strip() if isinstance(value, str) else ""
    if not url.startswith("https://") or len(url) == len("https://") \
            or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
        raise DraftError("Post %d: media.url must be an https:// address without spaces." % n)
    return url


def _parse_post(raw, n: int) -> Post:
    if not isinstance(raw, dict):
        raise DraftError("Post %d is not an object." % n)
    if not isinstance(raw.get("alias"), str) or not raw["alias"]:
        raise DraftError("Post %d has no alias." % n)
    if not isinstance(raw.get("text"), str) or (not raw["text"] and raw.get("media") is None):
        raise DraftError("Post %d has no text." % n)
    replies = raw.get("replies", [])
    if not isinstance(replies, list) or not all(isinstance(r, str) for r in replies):
        raise DraftError("Post %d: replies must be a list of strings." % n)
    media_type = media_path = media_url = None
    media = raw.get("media")
    if media is not None:
        if not isinstance(media, dict) or media.get("type") not in MEDIA_TYPES:
            raise DraftError("Post %d: media.type must be VIDEO or IMAGE." % n)
        has_path = media.get("path") not in (None, "")
        has_url = media.get("url") not in (None, "")
        if has_path == has_url:
            raise DraftError("Post %d: media needs exactly one of path or url." % n)
        media_type = media["type"]
        if has_path:
            if not isinstance(media["path"], str):
                raise DraftError("Post %d: media.path must be a string." % n)
            media_path = os.path.abspath(os.path.expanduser(media["path"]))
        else:
            media_url = _parse_media_url(media["url"], n)
    ai = raw.get("ai", False)
    if not isinstance(ai, bool):
        raise DraftError("Post %d: ai must be true or false." % n)
    return Post(
        alias=raw["alias"],
        lang=str(raw.get("lang", "")),
        local_time=str(raw.get("local_time", "")),
        text=raw["text"],
        replies=list(replies),
        gloss=str(raw.get("gloss", "")),
        localize=str(raw.get("localize", "")),
        media_type=media_type,
        media_path=media_path,
        media_url=media_url,
        ai=ai,
    )


def load_draft(path: str) -> Draft:
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        raise DraftError("Cannot read the draft file: %s" % e.strerror)
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise DraftError("Draft file is not valid JSON: %s" % path)
    posts = data.get("posts") if isinstance(data, dict) else None
    if not isinstance(posts, list) or not posts:
        raise DraftError("The draft has no posts list or it is empty.")
    return Draft(
        path=path,
        title=str(data.get("title", "")),
        posts=[_parse_post(p, i + 1) for i, p in enumerate(posts)],
        raw=raw,
    )


def posted_path(draft: Draft) -> str:
    return draft.path + ".posted.json"


def load_posted(draft: Draft) -> dict:
    path = posted_path(draft)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise DraftError("Cannot read the posted record file: %s" % e.strerror)
    except ValueError:
        data = None
    if not isinstance(data, dict) or not all(isinstance(r, dict) for r in data.values()):
        raise DraftError("Posted record file is corrupted: %s. Do not post until it is fixed." % path)
    return data


def is_posted(record: Optional[dict]) -> bool:
    return record is not None and record.get("status", POSTED) == POSTED


def is_uncertain(record: Optional[dict]) -> bool:
    return record is not None and not is_posted(record)


def save_posted(draft: Draft, data: dict) -> None:
    target = posted_path(draft)
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, target)
