import os
import shlex
import shutil
import stat
import sys
from typing import Callable, List, Tuple

from threads_cli import api, auth, config, profile

CLOUDFLARED_DOCS = "https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/"
RULES_TEMPLATE = """# Posting rules

## Writing rules

<!-- Example: Keep posts under 300 characters. No hashtags. -->

## Apps

| Name per country | Apple ID | Play package |
|---|---|---|
"""


def _python_version() -> Tuple[int, int]:
    return tuple(sys.version_info[:2])


def _which(name: str):
    return shutil.which(name)


def _mode(path: str) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


def _permission_problems() -> List[str]:
    conf = config.CONF_DIR
    if not os.path.isdir(conf):
        return []
    bad = []
    if _mode(conf) != 0o700:
        bad.append("%s is %o, expected 700. Run: chmod 700 %s" % (conf, _mode(conf), shlex.quote(conf)))
    for name in sorted(os.listdir(conf)):
        path = os.path.join(conf, name)
        if os.path.isfile(path) and _mode(path) != 0o600:
            bad.append("%s is %o, expected 600. Run: chmod 600 %s" % (path, _mode(path), shlex.quote(path)))
    return bad


def _ensure_rules(out: Callable) -> None:
    conf = config.CONF_DIR
    path = os.path.join(conf, "rules.md")
    if os.path.exists(path):
        out("[ok] rules.md exists")
        return
    os.makedirs(conf, mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(RULES_TEMPLATE)
    out("[ok] created rules.md")


def run(out: Callable = print) -> int:
    fixes = 0

    def ok(msg):
        out("[ok] %s" % msg)

    def fix(msg):
        nonlocal fixes
        fixes += 1
        out("[fix] %s" % msg)

    version = _python_version()
    if version < (3, 8):
        fix("Python 3.8 or newer is required")
    elif version < (3, 10):
        out("[note] Python %d.%d works, but 3.10 or newer is recommended: older versions no longer get security fixes"
            % version)
    else:
        ok("Python %d.%d" % version)

    path = _which("cloudflared")
    if path:
        ok("cloudflared found: %s" % path)
    elif _which("brew"):
        fix("cloudflared not found — install: brew install cloudflared")
    else:
        fix("cloudflared not found — install: %s" % CLOUDFLARED_DOCS)

    problems = _permission_problems()
    if problems:
        for p in problems:
            fix(p)
    elif os.path.isdir(config.CONF_DIR):
        ok("config folder permissions")

    try:
        data = config.load()
    except config.ConfigError as e:
        fix(config.scrub(str(e)))
        data = {"accounts": {}}
    accounts = data["accounts"]
    if not accounts:
        fix("No accounts connected. Run: guide")
    else:
        ok("%d account(s)" % len(accounts))
    for alias, acct in accounts.items():
        left = auth.days_left(acct)
        if left is not None and left <= 0:
            fix("%s: token expired — reconnect: connect" % alias)
            continue
        try:
            me = api.call("GET", "/me", {"fields": "id,username", "access_token": acct.get("token")})
            days = "%d days left" % left if left is not None else "expiry unknown"
            ok("%s: @%s token %s" % (alias, me.get("username", "?"), days))
        except api.ApiError as e:
            if e.network:
                fix("%s: could not reach the Threads API — check your connection" % alias)
                continue
            fix("%s: token rejected — reconnect: connect (%s)" % (alias, config.scrub(str(e)).replace("\n", " ")))
        miss = profile.missing(acct)
        if miss:
            fix("%s: profile missing %s. Run: account set %s --lang L --country C --tz TZ" % (alias, ", ".join(miss), alias))
    if accounts:
        if data.get("default_targets"):
            ok("default targets: %s" % " ".join(data["default_targets"]))
        else:
            fix("default targets are empty. Run: targets set <alias...>")
    _ensure_rules(out)
    return 1 if fixes else 0
