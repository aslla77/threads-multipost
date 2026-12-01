import os
import re
from typing import List, Optional

from threads_cli import config

ZONEINFO_DIR = "/usr/share/zoneinfo"
_LANG = re.compile(r"^[a-z]{2,3}(-[A-Za-z]{2,4})?$")
_COUNTRY = re.compile(r"^[A-Z]{2}$")
_TZ = re.compile(r"^[A-Za-z]+(?:[/_+-][A-Za-z0-9]+)*$")
_KEYS = ("lang", "country", "timezone")


class ProfileError(Exception):
    pass


def validate(lang: str, country: str, tz: str) -> None:
    if not _LANG.fullmatch(lang or ""):
        raise ProfileError("Invalid language code: %r (expected e.g. ko, ja, zh-Hant)" % lang)
    if not _COUNTRY.fullmatch(country or ""):
        raise ProfileError("Invalid country code: %r (expected two uppercase letters, e.g. KR)" % country)
    if not _TZ.fullmatch(tz or "") or ".." in tz or not os.path.isfile(os.path.join(ZONEINFO_DIR, tz)):
        raise ProfileError("Unknown timezone: %r (expected an IANA name, e.g. Asia/Seoul)" % tz)


def _load_with(alias: str) -> dict:
    data = config.load()
    if alias not in data["accounts"]:
        raise ProfileError("Unknown account alias: %s" % alias)
    return data


def _source_first(data: dict, targets: List[str]) -> List[str]:
    targets = list(dict.fromkeys(targets))
    src = [a for a in data["accounts"] if data["accounts"][a].get("source") and a in targets]
    if src:
        targets.remove(src[0])
        targets.insert(0, src[0])
    return targets


def apply_profile(data: dict, alias: str, lang: str, country: str, tz: str, source: Optional[bool] = None) -> None:
    data["accounts"][alias].update({"lang": lang, "country": country, "timezone": tz})
    if source is None:
        return
    if source:
        for a in data["accounts"].values():
            a["source"] = False
    data["accounts"][alias]["source"] = bool(source)
    if data.get("default_targets"):
        data["default_targets"] = _source_first(data, data["default_targets"])


def set_profile(alias: str, lang: str, country: str, tz: str, source: Optional[bool] = None) -> None:
    validate(lang, country, tz)
    data = _load_with(alias)
    apply_profile(data, alias, lang, country, tz, source)
    config.save(data)


def missing(acct: dict) -> List[str]:
    return [k for k in _KEYS if not acct.get(k)]


def set_targets(aliases: List[str]) -> None:
    data = config.load()
    unknown = [a for a in aliases if a not in data["accounts"]]
    if unknown:
        raise ProfileError("Unknown account alias: %s" % ", ".join(unknown))
    data["default_targets"] = _source_first(data, aliases)
    config.save(data)
