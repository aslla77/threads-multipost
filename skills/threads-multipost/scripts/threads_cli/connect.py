import html
import os
import re
import time
import urllib.parse
from typing import Optional

from threads_cli import api, config, i18n, localpage, profile

LONG_TOKEN_DAYS = 60
ALIAS_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")
ENTRY_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "threads_multipost.py")

COMMON_TZS = ("Asia/Seoul", "Asia/Tokyo", "Asia/Taipei", "Asia/Hong_Kong", "Asia/Shanghai", "Asia/Singapore",
              "Europe/London", "Europe/Paris", "Europe/Berlin", "America/New_York", "America/Chicago",
              "America/Los_Angeles", "Australia/Sydney", "UTC")

STYLE = """<style>:root{--accent:#2b59ff}body{font:15px -apple-system,sans-serif;max-width:520px;margin:40px auto;padding:0 16px;color:#111;background:#fff}
label{display:block;margin:14px 0 4px;font-weight:600}.hint{color:#666;font-size:13px;margin:2px 0 0}
input,select{width:100%;padding:8px;font:inherit;box-sizing:border-box;border:1px solid #ccc;border-radius:6px;background:#fff;color:#111}
fieldset{margin:22px 0 0;padding:0 14px 14px;border:1px solid #ddd;border-radius:6px}legend{font-weight:600;padding:0 6px}
.chk{display:flex;gap:8px;align-items:center;font-weight:400}.chk input{width:auto}
button{margin-top:18px;padding:10px 18px;font:inherit;background:var(--accent);color:#fff;border:0;border-radius:6px}
a{color:var(--accent)}.msg{padding:10px;border-radius:6px;background:#f2f2f2;margin:16px 0}</style>"""

FORM = """<form method="post" action="/{session}">
<label>{alias}</label><input name="alias" required placeholder="en">
<label>{app_id}</label><input name="app_id" required inputmode="numeric" pattern="[0-9]+" autocomplete="off">
<p class="hint">{app_id_where}</p>
<label>{token}</label><input name="token" type="password" required autocomplete="off">
<label>{secret}</label><input name="app_secret" type="password" autocomplete="off">
<fieldset><legend>{profile}</legend>
<label>{lang}</label><select name="lang"><option value=""></option>{lang_options}<option value="other">{lang_other_opt}</option></select>
<label>{lang_other}</label><input name="lang_other" placeholder="fr" autocomplete="off">
<label>{country}</label><input name="country" maxlength="2" placeholder="KR" style="text-transform:uppercase" autocomplete="off">
<label>{tz}</label><input name="timezone" list="tzs" autocomplete="off"><datalist id="tzs">{tz_options}</datalist>
<label class="chk" style="margin-top:14px"><input type="checkbox" name="source" value="1">{source}</label>
</fieldset>
<button>{save}</button></form>"""


def _validate_profile(lang, country, tz):
    filled = [bool(x) for x in (lang, country, tz)]
    if not any(filled):
        return False
    if not all(filled):
        raise ValueError("Fill language, country and time zone together, or leave all three empty.")
    profile.validate(lang, country, tz)
    return True


def save_token(alias: str, app_id: str, token: str, secret: str = "", lang: Optional[str] = None,
               country: Optional[str] = None, tz: Optional[str] = None, source: bool = False) -> str:
    alias, app_id, token, secret = alias.strip(), app_id.strip(), token.strip(), secret.strip()
    lang, country, tz = (x.strip() for x in (lang or "", country or "", tz or ""))
    if not ALIAS_RE.fullmatch(alias):
        raise ValueError("Alias must be 1-32 characters: letters, digits, _ or -, starting with a letter or digit.")
    if not re.fullmatch(r"[0-9]+", app_id):
        raise ValueError("App ID is required and must be digits only.")
    with_profile = _validate_profile(lang, country, tz)
    if source and not with_profile:
        raise ValueError("Fill language, country and time zone to mark this as the source account.")
    config.register_secret(token)
    config.register_secret(secret)
    if secret:
        try:
            r = api.call("GET", "/access_token", {"grant_type": "th_exchange_token", "client_secret": secret,
                                                  "access_token": token}, versioned=False)
            token = r["access_token"]
            config.register_secret(token)
            expires = time.time() + int(r.get("expires_in", 0))
            note = "Exchanged the short-lived token for a long-lived one."
        except api.ApiError as e:
            expires = time.time() + LONG_TOKEN_DAYS * 86400
            note = "Long-lived token exchange failed, using the token as entered. (%s)" % e
    else:
        expires = time.time() + LONG_TOKEN_DAYS * 86400
        note = "Treated as a long-lived token from the generator; expiry estimated at %d days." % LONG_TOKEN_DAYS
    me = api.call("GET", "/me", {"fields": "id,username", "access_token": token})
    data = config.load()
    acct = dict(data["accounts"].get(alias) or {})
    acct.update({
        "username": me["username"], "user_id": me["id"], "app_id": app_id,
        "token": token, "issued_at": time.time(), "expires_at": expires,
    })
    data["accounts"][alias] = acct
    if with_profile:
        profile.apply_profile(data, alias, lang, country, tz, True if source else None)
    config.save(data)
    return "Connected: @%s (expires in %.0f days). %s" % (me["username"], (expires - time.time()) / 86400, note)


def _render(session: str, lang: str, msg: str = "", saved: str = "") -> str:
    def t(key, **kw):
        return html.escape(i18n.t(key, lang, **kw))

    box = '<div class="msg">%s</div>' % html.escape(msg) if msg else ""
    if saved:
        return ('<!doctype html><html lang="%s"><meta charset="utf-8"><title>%s</title>%s<h2>%s</h2>'
                '<div class="msg">%s</div><p><b>%s</b></p><ul><li><a href="/%s">%s</a></li>'
                '<li>%s: <code>%s</code></li></ul></html>') % (
            lang, t("c_title"), STYLE, t("c_title"), html.escape(i18n.t("c_saved", lang, handle=saved)),
            t("c_next"), session, t("c_next_add"), t("c_next_doctor"),
            html.escape("python3 %s doctor" % ENTRY_PATH))
    lang_options = "".join('<option value="%s">%s</option>' % (code, html.escape(i18n.t("lang_name", code)))
                           for code in i18n.LANGS)
    tz_options = "".join('<option value="%s">' % z for z in COMMON_TZS)
    form = FORM.format(
        session=session, alias=t("c_alias"), app_id=t("c_app_id"), app_id_where=t("c_app_id_where"),
        token=t("c_token"), secret=t("c_secret"), profile=t("c_profile"), lang=t("c_lang"),
        lang_other=t("c_lang_other"), lang_other_opt=t("c_lang_other_opt"), country=t("c_country"), tz=t("c_tz"), source=t("c_source"),
        save=t("c_save"), lang_options=lang_options, tz_options=tz_options)
    return '<!doctype html><html lang="%s"><meta charset="utf-8"><title>%s</title>%s<h2>%s</h2>%s<p>%s</p>%s</html>' % (
        lang, t("c_title"), STYLE, t("c_title"), box, t("c_local", path=config.accounts_path()), form)


def _make_handler(session: str):
    class Handler(localpage.LocalHandler):
        def _page(self, msg="", saved=""):
            self.send_html(_render(session, i18n.page_lang(config.load()), msg, saved))

        def do_GET(self):
            if self.path != "/" + session:
                self.send_error(404)
                return
            self._page()

        def do_POST(self):
            if self.path != "/" + session:
                self.send_error(404)
                return
            n = int(self.headers.get("Content-Length", 0))
            f = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode()).items()}
            lang = f.get("lang", "").strip()
            if lang == "other":
                lang = f.get("lang_other", "").strip()
            saved = ""
            try:
                msg = save_token(f.get("alias", ""), f.get("app_id", ""), f.get("token", ""), f.get("app_secret", ""),
                                 lang=lang, country=f.get("country", "").strip().upper(),
                                 tz=f.get("timezone", ""), source=bool(f.get("source")))
                saved = config.load()["accounts"][f["alias"].strip()]["username"]
            except Exception as e:
                err = config.scrub(str(e))
                print("Failed: %s" % err, flush=True)
                self._page(i18n.t("c_failed", i18n.page_lang(config.load()), msg=err))
                return
            print(msg, flush=True)
            self._page(saved=saved)

    return Handler


def serve(open_browser: bool = True) -> None:
    localpage.serve(_make_handler, "Token page", open_browser)
