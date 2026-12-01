import os
import re
from typing import Dict, List, NamedTuple, Optional

from threads_cli import config, migrate, profile
from threads_cli.drafts import Draft, is_posted, is_uncertain

MAX_TEXT = 500
MAX_LINKS = 5
WARN_DAYS = 7
_LINK = re.compile(r"https?://")
MEDIA_EXTENSIONS = {"VIDEO": (".mp4", ".mov"), "IMAGE": (".jpg", ".jpeg", ".png")}


class Issue(NamedTuple):
    alias: str
    level: str
    message: str


def _check_text(alias: str, label: str, text: str) -> List[Issue]:
    issues = []
    if len(text) > MAX_TEXT:
        issues.append(Issue(alias, "error", "%s is %d characters (max %d)." % (label, len(text), MAX_TEXT)))
    links = len(_LINK.findall(text))
    if links > MAX_LINKS:
        issues.append(Issue(alias, "error", "%s has %d links (max %d)." % (label, links, MAX_LINKS)))
    return issues


def protected_folder(path: str) -> Optional[str]:
    return protected_real(os.path.realpath(path))


def protected_real(real: str) -> Optional[str]:
    for folder, label in ((config.CONF_DIR, "config folder"), (migrate.legacy_dir(), "legacy config folder")):
        if real.startswith(os.path.realpath(folder) + os.sep):
            return label
    return None


def _check_media(alias: str, post) -> List[Issue]:
    issues = []
    if post.media_url:
        if not post.ai:
            issues.append(Issue(alias, "warn", "AI label is off"))
        return issues
    allowed = MEDIA_EXTENSIONS[post.media_type]
    if not post.media_path.lower().endswith(allowed):
        issues.append(Issue(alias, "error", "%s files must be %s: %s"
                            % (post.media_type, "/".join(allowed), post.media_path)))
    label = protected_folder(post.media_path)
    if label:
        issues.append(Issue(alias, "error", "Files inside the %s cannot be uploaded: %s" % (label, post.media_path)))
    if not os.path.isfile(post.media_path):
        issues.append(Issue(alias, "error", "Media file not found: %s" % post.media_path))
    if not post.ai:
        issues.append(Issue(alias, "warn", "AI label is off"))
    return issues


def _check_limits(alias: str, post, quota: dict, days: Optional[float]) -> List[Issue]:
    issues = []
    if quota:
        if quota["posts_total"] - quota["posts_used"] < 1:
            issues.append(Issue(alias, "error", "No posts left in quota."))
        left = quota["replies_total"] - quota["replies_used"]
        if left < len(post.replies):
            issues.append(Issue(alias, "error", "Reply quota left (%d) is less than the number of replies (%d)." % (left, len(post.replies))))
    if days is not None:
        if days <= 0:
            issues.append(Issue(alias, "error", "Token has expired."))
        elif days < WARN_DAYS:
            issues.append(Issue(alias, "warn", "Token expires in %.1f days." % days))
    return issues


def check_draft(draft: Draft, accounts: dict, quotas: Dict[str, dict],
                days: Dict[str, Optional[float]], posted: dict) -> List[Issue]:
    issues = []
    seen = set()
    for post in draft.posts:
        alias = post.alias
        if is_posted(posted.get(alias)):
            issues.append(Issue(alias, "warn", "Already posted, skipped"))
            seen.add(alias)
            continue
        if is_uncertain(posted.get(alias)):
            issues.append(Issue(alias, "error", "Unclear whether this was posted. Check the profile before running again."))
            seen.add(alias)
            continue
        if alias not in accounts:
            issues.append(Issue(alias, "error", "Account is not registered."))
        else:
            miss = profile.missing(accounts[alias])
            if miss:
                issues.append(Issue(alias, "error", "Set language/country/timezone first: account set %s "
                                    "--lang <...> --country <...> --tz <...>" % alias))
        if alias in seen:
            issues.append(Issue(alias, "error", "The same account appears twice."))
        seen.add(alias)
        if not post.text.strip() and not post.media_type:
            issues.append(Issue(alias, "error", "Text is empty and there is no media."))
        issues.extend(_check_text(alias, "Text", post.text))
        for n, reply in enumerate(post.replies, 1):
            issues.extend(_check_text(alias, "Reply %d" % n, reply))
        if post.media_type:
            issues.extend(_check_media(alias, post))
        issues.extend(_check_limits(alias, post, quotas.get(alias), days.get(alias)))
    return issues


def has_errors(issues: List[Issue]) -> bool:
    return any(i.level == "error" for i in issues)
