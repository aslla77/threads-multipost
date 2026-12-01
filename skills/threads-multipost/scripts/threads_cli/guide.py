import html
import shlex
from typing import Optional

from threads_cli import config, i18n, localpage
from threads_cli.connect import ENTRY_PATH

DEV_URL = "https://developers.facebook.com/"
PERMISSIONS = ("threads_basic", "threads_content_publish", "threads_manage_replies")

STYLE = """<style>:root{--accent:#2b59ff}body{font:15px/1.6 -apple-system,sans-serif;max-width:640px;margin:40px auto;padding:0 16px;color:#111;background:#fff}
h2{margin-bottom:4px}.sub{color:#666;margin-top:0}ol{padding-left:0;list-style:none;counter-reset:s}
ol>li{counter-increment:s;position:relative;padding:12px 0 12px 44px;border-top:1px solid #ddd}
ol>li:before{content:counter(s);position:absolute;left:0;top:12px;width:28px;height:28px;border-radius:50%;background:#111;color:#fff;text-align:center;line-height:28px;font-weight:600}
li.warn{background:#f2f2f2;border-left:4px solid var(--accent);padding-left:52px}li.warn:before{left:8px;background:var(--accent)}
code{background:#f2f2f2;padding:2px 6px;border-radius:4px;font-size:13px}pre{background:#f2f2f2;padding:10px;border-radius:6px;overflow-x:auto;margin:8px 0 0}
pre code{padding:0}ul{color:#333}a{color:var(--accent)}h3{margin-top:28px}
@media(prefers-color-scheme:dark){a{color:#7d9bff}body{background:#111;color:#eee}.sub,ul{color:#aaa}ol>li{border-color:#333}ol>li:before{background:#eee;color:#111}li.warn,code,pre{background:#222}}</style>"""


def render(lang: str) -> str:
    def t(key, **kw):
        return html.escape(i18n.t(key, lang, **kw))

    def cmd(name):
        return "<pre><code>%s</code></pre>" % html.escape("python3 %s %s" % (shlex.quote(ENTRY_PATH), name))

    link = '<a href="%s" target="_blank" rel="noopener">developers.facebook.com</a>' % DEV_URL
    perms = "<ul>%s</ul>" % "".join("<li><code>%s</code></li>" % p for p in PERMISSIONS)
    steps = [
        "<li>%s</li>" % t("g_s1", link="\0").replace("\0", link),
        "<li>%s</li>" % t("g_s2"),
        "<li>%s</li>" % t("g_s3"),
        "<li>%s%s</li>" % (t("g_s4"), perms),
        "<li>%s</li>" % t("g_s5"),
        "<li>%s</li>" % t("g_s6"),
        '<li class="warn"><b>%s</b></li>' % t("g_s7_warn"),
        "<li>%s</li>" % t("g_s8"),
        "<li>%s%s</li>" % (t("g_s9"), cmd("connect")),
        "<li>%s%s</li>" % (t("g_s10"), cmd("doctor")),
    ]
    return ('<!doctype html><html lang="%s"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s</title>%s<h2>%s</h2><p class="sub">%s</p><ol>%s</ol><h3>%s</h3><p>%s</p><h3>%s</h3><ul><li>%s</li><li>%s</li></ul></html>') % (
        lang, t("g_title"), STYLE, t("g_title"), t("g_intro"), "".join(steps),
        t("g_more_title"), t("g_more"), t("g_remind_title"), t("g_remind1"), t("g_remind2"))


def _make_handler(session: str, lang: str):
    body = render(lang)

    class Handler(localpage.LocalHandler):
        def do_GET(self):
            if self.path != "/" + session:
                self.send_error(404)
                return
            self.send_html(body)

    return Handler


def serve(open_browser: bool = True, lang: Optional[str] = None) -> None:
    lang = lang or i18n.page_lang(config.load())
    localpage.serve(lambda session: _make_handler(session, lang), "Guide page", open_browser)
