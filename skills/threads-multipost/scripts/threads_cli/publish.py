import contextlib
import os
import shlex
import shutil
import tempfile
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

from threads_cli import api, approval, checks, drafts, media

CLI_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "threads_multipost.py")


class Result(NamedTuple):
    done: Dict[str, dict]
    failures: List[str]


class LockError(Exception):
    pass


class StaleMedia(Exception):
    pass


class ReplyRefused(Exception):
    pass


class ReplyUncertain(Exception):
    pass


UNCLEAR = "Unclear whether this was posted. Check the profile before running again."


def lock_path(draft) -> str:
    return draft.path + ".lock"


@contextlib.contextmanager
def _draft_lock(draft):
    path = lock_path(draft)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise LockError("Another run is already posting (lock file: %s). Check that the earlier run has finished." % path)
    except OSError as e:
        raise LockError("Could not create the lock file, nothing posted (%s): %s" % (path, e))
    with os.fdopen(fd, "w") as f:
        f.write(str(os.getpid()))
    try:
        yield
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.remove(path)


def reply_again(acct: dict, post_id: str, text: str) -> str:
    return api.post_text_or_media(acct, text, reply_to=post_id)


def reply_hint(draft, alias: str, post_id: str, n: int, text: str) -> str:
    return "python3 %s reply %s %s --text %s --draft %s --index %d --confirm" % (
        shlex.quote(CLI_PATH), shlex.quote(alias), shlex.quote(post_id), shlex.quote(text),
        shlex.quote(os.path.abspath(draft.path)), n)


def _text_mismatch(draft, alias: str, index: int, text: str) -> Optional[str]:
    post = next((p for p in draft.posts if p.alias == alias), None)
    if post is None or not 1 <= index <= len(post.replies) or post.replies[index - 1] != text:
        return "reply %d of %s in the draft differs from the text" % (index, alias)
    return None


def _record_mismatch(record: Optional[dict], alias: str, post_id: str) -> Optional[str]:
    if not drafts.is_posted(record) or record.get("post_id") != post_id:
        return "the original post of %s is not %s" % (alias, post_id)
    return None


def reply_problem(draft, alias: str, post_id: str, index: int, text: str) -> Optional[str]:
    record = drafts.load_posted(draft).get(alias)
    problem = _text_mismatch(draft, alias, index, text) or _record_mismatch(record, alias, post_id)
    if problem:
        return "Reply refused: %s" % problem
    if index in record.get("publishing_replies", []):
        return "[%s] Reply %d: %s" % (alias, index, UNCLEAR)
    if index not in record.get("failed_replies", []):
        return "Reply refused: reply %d of %s is not marked as failed in the posted record" % (index, alias)
    return None


def reply_with_record(draft, acct: dict, alias: str, post_id: str, index: int, text: str) -> Tuple[str, str]:
    with _draft_lock(draft):
        problem = reply_problem(draft, alias, post_id, index, text)
        if problem:
            raise ReplyRefused(problem)
        cid = api.create_container(acct, text, reply_to=post_id)
        api.wait_finished(acct, cid)
        # same as posts: mark first so a lost publish response cannot lead to a second reply
        posted = drafts.load_posted(draft)
        posted[alias].setdefault("publishing_replies", []).append(index)
        drafts.save_posted(draft, posted)
        try:
            reply_id = api.publish(acct, cid)
        except api.ApiError as e:
            raise ReplyUncertain("[%s] Reply %d: %s (%s)" % (alias, index, UNCLEAR, e))
        try:
            note = record_reply(draft, alias, post_id, index, text, reply_id)
        except (drafts.DraftError, OSError) as e:
            note = ("Failed to update the posted record (%s). Reply %d of %s is already posted (reply id %s), "
                    "do not run again." % (e, index, alias, reply_id))
        return reply_id, note


def record_reply(draft, alias: str, post_id: str, index: int, text: str, reply_id: str) -> str:
    mismatch = _text_mismatch(draft, alias, index, text)
    if mismatch:
        return "Posted record unchanged: %s" % mismatch
    posted = drafts.load_posted(draft)
    record = posted.get(alias)
    mismatch = _record_mismatch(record, alias, post_id)
    if mismatch:
        return "Posted record unchanged: %s" % mismatch
    record.setdefault("replies", []).append(reply_id)
    record["failed_replies"] = [n for n in record.get("failed_replies", []) if n != index]
    pending = [n for n in record.pop("publishing_replies", []) if n != index]
    if pending:
        record["publishing_replies"] = pending
    drafts.save_posted(draft, posted)
    return "Posted record updated: %s reply %d" % (alias, index)


def _saver(draft, posted: dict, alias: str, post_id: str, fail: Callable[[str], None]):
    def save():
        try:
            drafts.save_posted(draft, posted)
        except OSError as e:
            fail("[%s] Failed to save the posted record (%s). This account is already posted (post_id %s), do not run again."
                 % (alias, e, post_id))
    return save


def _publish_original(post, acct: dict, media_url, posted: dict, draft, fail: Callable[[str], None]) -> Optional[str]:
    alias = post.alias
    if post.media_type:
        cid = api.create_container(acct, post.text, post.media_type, media_url, ai=post.ai)
    else:
        cid = api.create_container(acct, post.text, ai=post.ai)
    api.wait_finished(acct, cid)
    # if the publish response is lost we cannot know whether it posted, so record first to keep a rerun from double-posting
    posted[alias] = {"status": drafts.PUBLISHING, "container_id": cid}
    try:
        drafts.save_posted(draft, posted)
    except OSError as e:
        del posted[alias]
        fail("[%s] Could not save the posted record, nothing posted: %s" % (alias, e))
        return None
    try:
        return api.publish(acct, cid)
    except api.ApiError as e:
        fail("[%s] Unclear whether this was posted. Check the profile before running again. (%s)" % (alias, e))
        return None


def _post_one(post, acct: dict, media_url, posted: dict, draft,
              out: Callable[[str], None], fail: Callable[[str], None]) -> bool:
    alias = post.alias
    post_id = _publish_original(post, acct, media_url, posted, draft, fail)
    if post_id is None:
        return False
    record = {"status": drafts.POSTED, "post_id": post_id, "permalink": "", "replies": [], "failed_replies": []}
    posted[alias] = record
    save = _saver(draft, posted, alias, post_id, fail)
    save()
    try:
        record["permalink"] = api.permalink(acct, post_id) or ""
    except Exception:
        pass
    save()
    for n, text in enumerate(post.replies, 1):
        try:
            record["replies"].append(reply_again(acct, post_id, text))
        except api.ApiError as e:
            record["failed_replies"].append(n)
            fail("[%s] Reply %d failed: %s. Retry with: %s" % (alias, n, e, reply_hint(draft, alias, post_id, n, text)))
        save()
    out("[%s] Posted: %s (replies %d/%d)" % (alias, record["permalink"], len(record["replies"]), len(post.replies)))
    return True


def _stage_media(paths: List[str], tmp: str) -> Dict[str, str]:
    # the tunnel serves private copies, so a file changed after the approval check cannot reach Meta
    staged = {}
    for i, path in enumerate(dict.fromkeys(paths)):
        real = os.path.realpath(path)
        label = checks.protected_real(real)
        if label:
            raise media.MediaError("Files inside the %s cannot be uploaded: %s" % (label, path))
        folder = os.path.join(tmp, str(i))
        os.mkdir(folder, 0o700)
        dest = os.path.join(folder, os.path.basename(path))
        try:
            shutil.copyfile(real, dest)
        except OSError as e:
            raise media.MediaError("Could not copy the media file %s: %s" % (path, e.strerror or e))
        staged[path] = dest
    return staged


def _check_staged(draft, staged: Dict[str, str], verify) -> None:
    if verify is None:
        return
    digests = {p.media_path: approval.media_digest(staged.get(p.media_path, p.media_path))
               for p in draft.posts if p.media_path}
    if not verify(digests):
        raise StaleMedia()


def _post_all(draft, accounts: dict, out: Callable[[str], None], fail: Callable[[str], None],
              verify=None) -> Dict[str, dict]:
    posted = drafts.load_posted(draft)
    todo = []
    for post in draft.posts:
        record = posted.get(post.alias)
        if drafts.is_posted(record):
            out("[%s] Already posted, skipped: %s" % (post.alias, record.get("permalink", "")))
        elif record is not None:
            fail("[%s] Unclear whether this was posted. Check the profile before running again. Skipped" % post.alias)
        else:
            todo.append(post)
    done = {}
    if not todo:
        return done
    paths = [p.media_path for p in todo if p.media_path]
    urls = {}
    with contextlib.ExitStack() as stack:
        if paths or any(p.media_url for p in todo):
            try:
                if paths:
                    tmp = tempfile.mkdtemp(prefix="threads-multipost-media-")
                    stack.callback(shutil.rmtree, tmp, True)
                    staged = _stage_media(paths, tmp)
                    _check_staged(draft, staged, verify)
                    tunnel = stack.enter_context(media.MediaTunnel(list(staged.values())))
                    urls = {path: tunnel.urls[copy] for path, copy in staged.items()}
                for post in todo:
                    if post.media_url:
                        urls[post.media_url] = post.media_url
                for url in urls.values():
                    media.collector_check(url)
            except media.MediaError as e:
                fail("Media check failed, nothing posted to any account: %s" % e)
                return done
        for post in todo:
            acct = accounts.get(post.alias)
            if not acct:
                fail("[%s] Account is not registered" % post.alias)
                continue
            try:
                ok = _post_one(post, acct, urls.get(post.media_path or post.media_url), posted, draft, out, fail)
            except api.ApiError as e:
                fail("[%s] Failed: %s" % (post.alias, e))
                continue
            if ok:
                done[post.alias] = posted[post.alias]
    return done


def publish_draft(draft, accounts: dict, out: Callable[[str], None] = print, verify=None) -> Result:
    failures = []  # type: List[str]

    def fail(msg: str) -> None:
        out(msg)
        failures.append(msg)

    try:
        with _draft_lock(draft):
            done = _post_all(draft, accounts, out, fail, verify)
    except LockError as e:
        fail(str(e))
        done = {}
    return Result(done, failures)
