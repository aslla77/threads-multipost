import hashlib
import json
from typing import Dict, Optional, Tuple

Digest = Optional[Tuple[int, str]]
STALE_PREVIEW = ("The draft, a media file or a target account changed after the last preview. "
                 "Show the preview again and get approval.")


def previewed_path(draft_path: str) -> str:
    return draft_path + ".previewed"


def media_digest(path: str) -> Digest:
    h = hashlib.sha256()
    size = 0
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
                size += len(chunk)
    except OSError:
        return None
    return size, h.hexdigest()


def media_digests(draft) -> Dict[str, Digest]:
    return {p.media_path: media_digest(p.media_path) for p in draft.posts if p.media_path}


def fingerprint(draft, accounts: dict, digests: Optional[Dict[str, Digest]] = None) -> str:
    digests = media_digests(draft) if digests is None else digests
    posts = []
    for p in draft.posts:
        digest = digests.get(p.media_path) if p.media_path else None
        posts.append({
            "alias": p.alias,
            "user_id": str((accounts.get(p.alias) or {}).get("user_id") or ""),
            "media_path": p.media_path,
            "media_size": digest[0] if digest else None,
            "media_sha256": digest[1] if digest else None,
            "media_url": p.media_url,
        })
    doc = {"draft_sha256": hashlib.sha256(draft.raw).hexdigest(), "posts": posts}
    return hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()


def mark_previewed(draft, accounts: dict, digests: Optional[Dict[str, Digest]] = None) -> None:
    with open(previewed_path(draft.path), "w", encoding="utf-8") as f:
        f.write(fingerprint(draft, accounts, digests))


def _recorded(draft_path: str) -> Optional[str]:
    try:
        with open(previewed_path(draft_path), encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


def matches_preview(draft, accounts: dict, digests: Optional[Dict[str, Digest]] = None) -> bool:
    return _recorded(draft.path) == fingerprint(draft, accounts, digests)
