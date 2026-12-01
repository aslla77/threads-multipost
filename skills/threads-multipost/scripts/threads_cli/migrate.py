import os
import shutil
from typing import Optional

from threads_cli import config

LEGACY_ENV = "THREADS_MULTIPOST_LEGACY_HOME"
LEGACY_DIR = os.environ.get(LEGACY_ENV) or os.path.expanduser("~/.config/threads-skill")
MARKER = "MIGRATED"


def _tighten(path: str) -> None:
    os.chmod(path, 0o700)
    for root, dirs, files in os.walk(path):
        for d in dirs:
            if not os.path.islink(os.path.join(root, d)):
                os.chmod(os.path.join(root, d), 0o700)
        for f in files:
            if not os.path.islink(os.path.join(root, f)):
                os.chmod(os.path.join(root, f), 0o600)


def legacy_dir() -> str:
    return os.environ.get(LEGACY_ENV) or LEGACY_DIR


def maybe_migrate() -> Optional[str]:
    if os.environ.get("THREADS_MULTIPOST_HOME") and not os.environ.get(LEGACY_ENV):
        return None
    legacy = legacy_dir()
    new = config.CONF_DIR
    if os.path.exists(new):
        return None
    if not os.path.isdir(legacy) or os.path.exists(os.path.join(legacy, MARKER)):
        return None
    tmp = new + ".migrating"
    if os.path.lexists(tmp):
        shutil.rmtree(tmp)
    try:
        shutil.copytree(legacy, tmp, symlinks=True)
        _tighten(tmp)
        os.rename(tmp, new)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    with open(os.path.join(legacy, MARKER), "w", encoding="utf-8") as f:
        f.write("copied to %s\n" % new)
    return "Settings migrated from %s to %s (the old folder was left in place)." % (legacy, new)
