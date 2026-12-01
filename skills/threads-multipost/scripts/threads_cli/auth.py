import time
from typing import Optional, Tuple

from threads_cli import api, config

REFRESH_AFTER = 86400
WARN_DAYS = 7


def days_left(acct: dict, now: Optional[float] = None) -> Optional[float]:
    if acct.get("expires_at") is None:
        return None
    now = time.time() if now is None else now
    return (acct["expires_at"] - now) / 86400


def ensure_fresh(alias: str, now: Optional[float] = None) -> Tuple[dict, Optional[str]]:
    now = time.time() if now is None else now
    alias, acct = config.get_account(alias)
    left = days_left(acct, now)
    if left is not None and left <= 0:
        return acct, "Token expired: save it again with connect"
    warnings = []
    if now - acct.get("issued_at", 0) >= REFRESH_AFTER:
        try:
            r = api.call("GET", "/refresh_access_token",
                         {"grant_type": "th_refresh_token", "access_token": acct["token"]},
                         versioned=False)
            data = config.load()
            acct = data["accounts"][alias]
            acct["token"] = r["access_token"]
            acct["issued_at"] = now
            acct["expires_at"] = now + r["expires_in"]
            config.save(data)
            config.register_secret(acct["token"])
            left = days_left(acct, now)
        except (api.ApiError, KeyError, OSError, TypeError, ValueError) as e:
            warnings.append(config.scrub("Token refresh failed: %s" % e))
    if left is not None and left < WARN_DAYS:
        warnings.append("Token expires in %d days" % int(left))
    return acct, "; ".join(warnings) or None
