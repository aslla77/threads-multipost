import argparse
from typing import Dict, List, NamedTuple, Optional, Tuple

from threads_cli import api, approval, auth, checks, config, connect, doctor, drafts, guide, i18n, media, migrate, preview, profile, publish

STALE_PREVIEW = approval.STALE_PREVIEW


class Inspection(NamedTuple):
    draft: drafts.Draft
    accounts: dict
    quotas: Dict[str, dict]
    days: Dict[str, Optional[float]]
    issues: List[checks.Issue]
    nothing_left: bool


def _fresh_accounts(draft) -> Tuple[dict, Dict[str, dict], Dict[str, Optional[float]]]:
    registered = config.load()["accounts"]
    quotas, days = {}, {}
    for alias in dict.fromkeys(p.alias for p in draft.posts):
        if alias not in registered:
            continue
        acct, warning = auth.ensure_fresh(alias)
        if warning:
            print("[%s] %s" % (alias, warning))
        days[alias] = auth.days_left(acct)
        try:
            quotas[alias] = api.quota(acct)
        except api.ApiError as e:
            print("[%s] Quota lookup failed, skipped: %s" % (alias, e))
    return config.load()["accounts"], quotas, days


def _inspect(path: str) -> Inspection:
    draft = drafts.load_draft(path)
    posted = drafts.load_posted(draft)
    accounts, quotas, days = _fresh_accounts(draft)
    issues = checks.check_draft(draft, accounts, quotas, days, posted)
    nothing_left = all(drafts.is_posted(posted.get(p.alias)) for p in draft.posts)
    return Inspection(draft, accounts, quotas, days, issues, nothing_left)


def _print_issues(ins: Inspection) -> None:
    for i in ins.issues:
        print("[%s] %s: %s" % (i.alias, "error" if i.level == "error" else "warning", i.message))
    errors = sum(1 for i in ins.issues if i.level == "error")
    if errors:
        print("Cannot post: %d error(s)" % errors)
    elif ins.nothing_left:
        print("Already posted to every account, nothing to post")
    else:
        print("Ready to post")


def cmd_accounts(args) -> int:
    data = config.load()
    if not data["accounts"]:
        print("No accounts connected. Run: guide")
        return 0
    for alias in data["accounts"]:
        acct, warning = auth.ensure_fresh(alias)
        left = auth.days_left(acct)
        miss = profile.missing(acct)
        prof = "profile missing" if miss else "%s/%s/%s" % (acct["lang"], acct["country"], acct["timezone"])
        print("%s %s @%s token %s  %s%s" % (
            "*" if alias == data.get("active") else " ", alias, acct.get("username", "?"),
            "%d days left" % left if left is not None else "expiry unknown", prof,
            "  source" if acct.get("source") else ""))
        if warning:
            print("  %s" % warning)
    print("Default targets: %s" % (" ".join(data.get("default_targets") or []) or "(none)"))
    return 0


def cmd_use(args) -> int:
    config.set_active(args.alias)
    _, acct = config.get_account(args.alias)
    print("Active account: @%s" % acct.get("username", args.alias))
    return 0


def cmd_account_set(args) -> int:
    profile.set_profile(args.alias, args.lang, args.country, args.tz, source=args.source)
    print("Profile saved for %s" % args.alias)
    return 0


def cmd_ui_lang_set(args) -> int:
    data = config.load()
    data["ui_lang"] = args.lang
    config.save(data)
    print("UI language: %s" % args.lang)
    return 0


def cmd_ui_lang_show(args) -> int:
    data = config.load()
    print(data.get("ui_lang") if data.get("ui_lang") in i18n.LANGS else "auto (%s)" % i18n.page_lang(data))
    return 0


def cmd_targets_set(args) -> int:
    profile.set_targets(args.aliases)
    print("Default targets: %s" % " ".join(config.load()["default_targets"]))
    return 0


def cmd_targets_show(args) -> int:
    print(" ".join(config.load().get("default_targets") or []) or "(none)")
    return 0


def cmd_connect(args) -> int:
    connect.serve(open_browser=not args.no_open)
    return 0


def cmd_guide(args) -> int:
    guide.serve(open_browser=not args.no_open, lang=args.lang)
    return 0


def cmd_preview(args) -> int:
    ins = _inspect(args.draft)
    digests = approval.media_digests(ins.draft)
    html_text = preview.render(ins.draft, ins.accounts, ins.issues, ins.quotas, ins.days,
                                i18n.page_lang(config.load()), digests=digests)
    print("Preview: %s" % preview.write_and_open(ins.draft, html_text, open_browser=not args.no_open))
    approval.mark_previewed(ins.draft, ins.accounts, digests)
    _print_issues(ins)
    return 2 if checks.has_errors(ins.issues) else 0


def cmd_post(args) -> int:
    ins = _inspect(args.draft)
    _print_issues(ins)
    if checks.has_errors(ins.issues):
        return 2
    if ins.nothing_left:
        return 0
    if not approval.matches_preview(ins.draft, ins.accounts):
        if args.confirm:
            print(STALE_PREVIEW)
            return 2
        print("Warning: %s" % STALE_PREVIEW)
    if not args.confirm:
        for p in ins.draft.posts:
            print("[%s] text %d chars, %d replies%s" % (p.alias, len(p.text), len(p.replies),
                                              ", media %s" % p.media_type if p.media_type else ""))
        print("Not posted: --confirm was not given.")
        return 0
    try:
        result = publish.publish_draft(ins.draft, ins.accounts,
                                       verify=lambda digests: approval.matches_preview(ins.draft, ins.accounts, digests))
    except publish.StaleMedia:
        print(STALE_PREVIEW)
        return 2
    return 3 if result.failures else 0


def cmd_reply(args) -> int:
    if (args.draft is None) != (args.index is None):
        raise drafts.DraftError("--draft and --index must be used together.")
    draft = drafts.load_draft(args.draft) if args.draft else None
    alias, acct = config.get_account(args.alias)
    if draft is not None:
        problem = publish.reply_problem(draft, alias, args.post_id, args.index, args.text)
        if problem:
            print(problem)
            print("Not posted.")
            return 2
    if not args.confirm:
        print("[%s] reply to %s, %d chars:" % (alias, args.post_id, len(args.text)))
        print(args.text)
        print("Not posted: --confirm was not given.")
        return 0
    auth.ensure_fresh(alias)
    _, acct = config.get_account(alias)
    note = None
    if draft is None:
        reply_id = publish.reply_again(acct, args.post_id, args.text)
    else:
        try:
            reply_id, note = publish.reply_with_record(draft, acct, alias, args.post_id, args.index, args.text)
        except (publish.ReplyRefused, publish.LockError) as e:
            print(e)
            print("Not posted.")
            return 2
        except publish.ReplyUncertain as e:
            print(e)
            return 3
    try:
        print("Reply posted: %s" % api.permalink(acct, reply_id))
    except Exception:
        print("Reply posted: %s (permalink lookup failed)" % reply_id)
    if note:
        print(note)
    return 0


def cmd_doctor(args) -> int:
    return doctor.run()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="threads_multipost.py", description="Threads multi-account poster")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("accounts").set_defaults(func=cmd_accounts)
    s = sub.add_parser("use")
    s.add_argument("alias")
    s.set_defaults(func=cmd_use)
    s = sub.add_parser("account").add_subparsers(dest="account_cmd", required=True).add_parser("set")
    s.add_argument("alias")
    s.add_argument("--lang", required=True)
    s.add_argument("--country", required=True)
    s.add_argument("--tz", required=True)
    g = s.add_mutually_exclusive_group()
    g.add_argument("--source", dest="source", action="store_const", const=True, default=None)
    g.add_argument("--no-source", dest="source", action="store_const", const=False)
    s.set_defaults(func=cmd_account_set)
    t = sub.add_parser("targets").add_subparsers(dest="targets_cmd", required=True)
    s = t.add_parser("set")
    s.add_argument("aliases", nargs="+")
    s.set_defaults(func=cmd_targets_set)
    t.add_parser("show").set_defaults(func=cmd_targets_show)
    u = sub.add_parser("ui-lang").add_subparsers(dest="ui_lang_cmd", required=True)
    s = u.add_parser("set")
    s.add_argument("lang", choices=i18n.LANGS)
    s.set_defaults(func=cmd_ui_lang_set)
    u.add_parser("show").set_defaults(func=cmd_ui_lang_show)
    sub.add_parser("doctor").set_defaults(func=cmd_doctor)
    s = sub.add_parser("connect")
    s.add_argument("--no-open", action="store_true")
    s.set_defaults(func=cmd_connect)
    s = sub.add_parser("guide")
    s.add_argument("--lang", choices=i18n.LANGS)
    s.add_argument("--no-open", action="store_true")
    s.set_defaults(func=cmd_guide)
    s = sub.add_parser("preview")
    s.add_argument("draft")
    s.add_argument("--no-open", action="store_true")
    s.set_defaults(func=cmd_preview)
    s = sub.add_parser("post")
    s.add_argument("draft")
    s.add_argument("--confirm", action="store_true")
    s.set_defaults(func=cmd_post)
    s = sub.add_parser("reply")
    s.add_argument("alias")
    s.add_argument("post_id")
    s.add_argument("--text", required=True)
    s.add_argument("--draft")
    s.add_argument("--index", type=int)
    s.add_argument("--confirm", action="store_true")
    s.set_defaults(func=cmd_reply)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        notice = migrate.maybe_migrate()
        if notice:
            print(notice)
        return args.func(args)
    except (api.ApiError, drafts.DraftError, config.ConfigError, media.MediaError, profile.ProfileError, OSError, ValueError) as e:
        print(config.scrub(str(e)).replace("\n", " "))
        return 1
