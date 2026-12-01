import json
import os
from typing import Optional, Tuple

CONF_DIR = os.environ.get("THREADS_MULTIPOST_HOME") or os.path.expanduser("~/.config/threads-multipost")
_SECRETS = set()


def accounts_path() -> str:
    return os.path.join(CONF_DIR, "accounts.json")


def __getattr__(name: str):
    if name == "ACCOUNTS_PATH":
        return accounts_path()
    raise AttributeError(name)


class ConfigError(Exception):
    pass


def register_secret(value: Optional[str]) -> None:
    if value:
        _SECRETS.add(value)


def scrub(text: str) -> str:
    for s in _SECRETS:
        text = text.replace(s, "***")
    return text


def load() -> dict:
    if not os.path.exists(accounts_path()):
        return {"active": None, "accounts": {}}
    try:
        with open(accounts_path(), encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        raise ConfigError("Cannot read the accounts file: %s" % e.strerror)
    except ValueError:
        data = None
    if (not isinstance(data, dict) or not isinstance(data.get("accounts"), dict)
            or not all(isinstance(a, dict) for a in data["accounts"].values())):
        raise ConfigError("Accounts file is corrupted: %s. Save tokens again with connect." % accounts_path())
    for a in data["accounts"].values():
        register_secret(a.get("token"))
        register_secret(a.get("app_secret"))
    return data


def save(data: dict) -> None:
    for acct in data.get("accounts", {}).values():
        acct.pop("app_secret", None)
    ap = accounts_path()
    os.makedirs(CONF_DIR, mode=0o700, exist_ok=True)
    os.chmod(CONF_DIR, 0o700)
    tmp = ap + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ap)
    os.chmod(ap, 0o600)


def get_account(alias: Optional[str]) -> Tuple[str, dict]:
    data = load()
    alias = alias or data.get("active")
    if not alias or alias not in data["accounts"]:
        raise ConfigError("No such account or wrong alias: %s" % alias)
    return alias, data["accounts"][alias]


def set_active(alias: str) -> None:
    data = load()
    if alias not in data["accounts"]:
        raise ConfigError("No such account or wrong alias: %s" % alias)
    data["active"] = alias
    save(data)
