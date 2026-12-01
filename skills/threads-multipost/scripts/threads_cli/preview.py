import html
import os
import re
import webbrowser
from typing import Dict, List, Optional

from threads_cli import i18n
from threads_cli.checks import Issue
from threads_cli.drafts import Draft, Post

CSS = """
:root{--bg:#f6f6f5;--card:#fff;--fg:#111;--mute:#777;--line:#e3e3e0;--accent:#2b59ff;--err:#c62828}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,"Apple SD Gothic Neo","PingFang TC","Hiragino Sans",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:28px 16px 64px}
h1{font-size:20px;margin:0 0 4px}
.sub{color:var(--mute);font-size:13px;margin-bottom:20px}
.target{border:2px solid var(--fg);background:var(--card);border-radius:10px;padding:12px 16px;margin-bottom:16px;font-size:18px;overflow-wrap:anywhere}
.target .tl{color:var(--mute)}
.target .cnt{color:var(--accent);font-weight:700;white-space:nowrap}
.banner{background:var(--err);color:#fff;font-weight:700;border-radius:10px;padding:10px 16px;margin-bottom:16px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:0 0 6px;color:var(--mute);font-size:12px;letter-spacing:.06em}
.row{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:14px}
.post,.tr{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;min-width:0}
.row.main .post{border:2px solid var(--fg)}
.who{display:flex;align-items:center;gap:10px;margin-bottom:8px}
.av{width:34px;height:34px;border-radius:50%;background:var(--fg);color:#fff;display:grid;place-items:center;font-weight:700;font-size:13px;flex:none}
.acct{font-weight:700}
.meta{font-size:12px;color:var(--mute)}
.text{white-space:pre-wrap;overflow-wrap:anywhere}
.media{margin-top:10px;font-size:13px;color:var(--mute);overflow-wrap:anywhere}
details{margin-top:12px;border-top:1px solid var(--line);padding-top:8px}
summary{cursor:pointer;color:var(--mute);font-size:13px;list-style:none}
summary::-webkit-details-marker{display:none}
summary::before{content:"▸ ";}
details[open] summary::before{content:"▾ ";}
.reply{display:flex;gap:10px;margin-top:10px;padding-left:12px;border-left:2px solid var(--line)}
.reply .av{width:26px;height:26px;font-size:11px}
.reply .text{font-size:14px}
.reply a{color:var(--accent);text-decoration:none}
.tr h3{font-size:13px;margin:0 0 6px;color:var(--mute);font-weight:600}
.tr p{margin:0 0 10px;white-space:pre-wrap}
.loc{font-size:13px}
.loc b{color:var(--accent);font-weight:600}
.status{margin-top:12px;border-top:1px solid var(--line);padding-top:8px;font-size:12px;color:var(--mute);text-align:right}
.status .e{color:var(--err);font-weight:600}
.status .w{color:var(--mute)}
@media (max-width:760px){.row,.cols{grid-template-columns:1fr}.cols span:last-child{display:none}}
"""

MEDIA_KEY = {"VIDEO": "p_media_video", "IMAGE": "p_media_image"}


def _t(key: str, lang: str, **kw) -> str:
    return html.escape(i18n.t(key, lang, **kw))


def _tn(key: str, lang: str, count, **kw) -> str:
    return html.escape(i18n.tn(key, lang, count, **kw))


def _linkify(s: str) -> str:
    return re.sub(r"(https?://[^\s]+)", r'<a href="\1" target="_blank" rel="noopener">\1</a>', html.escape(s))


def _size(n: int) -> str:
    if n < 1024:
        return "%d B" % n
    if n < 1024 * 1024:
        return "%.1f KB" % (n / 1024.0)
    return "%.1f MB" % (n / 1048576.0)


def _media_name(post: Post, digests: Dict[str, Optional[tuple]]) -> str:
    if not post.media_path:
        return post.media_url or ""
    name = os.path.basename(post.media_path)
    digest = digests.get(post.media_path)
    return "%s (%s, sha256 %s)" % (name, _size(digest[0]), digest[1][:8]) if digest else name


def _media_line(post: Post, lang: str, digests: Optional[Dict[str, Optional[tuple]]] = None) -> str:
    parts = []
    if post.media_path or post.media_url:
        name = _media_name(post, digests or {})
        parts.append("%s: %s" % (_t(MEDIA_KEY.get(post.media_type or "", "p_media_other"), lang), html.escape(name)))
    if post.ai:
        parts.append(_t("p_ai", lang))
    return '<div class="media">%s</div>' % " · ".join(parts) if parts else ""


def _card(handle: str, post: Post, lang: str, digests=None) -> str:
    initial = html.escape(handle[:1].upper())
    handle_e = html.escape(handle)
    replies = "".join(
        '<div class="reply"><div class="av">%s</div><div><div class="acct">%s</div><div class="text">%s</div></div></div>'
        % (initial, handle_e, _linkify(r))
        for r in post.replies
    )
    n = len(post.replies)
    details = '<details><summary>%s</summary>%s</details>' % (_tn("p_replies", lang, n, n=n), replies) if post.replies else ""
    sub = html.escape("%s · %s" % (post.lang or post.alias, post.local_time))
    return (
        '<div class="post"><div class="who"><div class="av">%s</div><div><div class="acct">@%s</div>'
        '<div class="meta">%s</div></div></div><div class="text">%s</div>%s%s'
        % (initial, handle_e, sub, html.escape(post.text), _media_line(post, lang, digests), details)
    )


def _status(alias: str, issues: List[Issue], quota: Optional[dict], days: Optional[float], lang: str) -> str:
    lines = ['<div class="%s">%s</div>' % ("e" if i.level == "error" else "w", html.escape(i.message))
             for i in issues if i.alias == alias]
    left = "%d/%d" % (quota["posts_total"] - quota["posts_used"], quota["posts_total"]) if quota else "-"
    whole = int(days) if days is not None else None
    lines.append(_tn("p_quota", lang, whole, left=left, days="-" if whole is None else whole))
    return '<div class="status">%s</div>' % "".join(lines)


def _row(index: int, post: Post, accounts: dict, issues, quotas, days, lang: str, digests=None) -> str:
    handle = (accounts.get(post.alias) or {}).get("username") or post.alias
    gloss = post.gloss
    right = '<div class="tr">%s<div class="loc"><b>%s</b> %s</div></div>' % (
        ('<h3>%s</h3><p>%s</p>' % (_t("p_gloss", lang), html.escape(gloss))) if gloss
        else '<h3>%s</h3><p>%s</p>' % (_t("p_original", lang), _t("p_original_note", lang)),
        _t("p_localize", lang),
        html.escape(post.localize) if post.localize else _t("p_none", lang),
    )
    left = _card(handle, post, lang, digests) + _status(
        post.alias, issues, quotas.get(post.alias), days.get(post.alias), lang) + "</div>"
    return '<div class="row%s">%s%s</div>' % (" main" if index == 0 else "", left, right)


def _banner(draft: Draft, accounts: dict, lang: str) -> str:
    handles = ", ".join(
        "@" + html.escape((accounts.get(p.alias) or {}).get("username") or p.alias) for p in draft.posts)
    return '<div class="target"><span class="tl">%s</span> <b>%s</b> <span class="cnt">%s</span></div>' % (
        _t("p_posting_to", lang), handles, _tn("p_count", lang, len(draft.posts), n=len(draft.posts)))


def render(draft: Draft, accounts: dict, issues: List[Issue], quotas: Dict[str, dict],
           days: Dict[str, Optional[float]], lang: str = "en", digests: Optional[dict] = None) -> str:
    errors = sum(1 for i in issues if i.level == "error")
    banner = '<div class="banner">%s</div>' % _tn("p_blocked", lang, errors, n=errors) if errors else ""
    rows = "".join(_row(n, p, accounts, issues, quotas, days, lang, digests) for n, p in enumerate(draft.posts))
    title = html.escape(draft.title) if draft.title else _t("p_title", lang)
    return (
        '<!doctype html><html lang="%s"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>%s</title><style>%s</style><div class="wrap">%s<h1>%s</h1>'
        '<div class="sub">%s</div>%s'
        '<div class="cols"><span>%s</span><span>%s</span></div>%s</div>'
        % (html.escape(lang), title, CSS, _banner(draft, accounts, lang), title, _tn("p_sub", lang, len(draft.posts), n=len(draft.posts)),
           banner, _t("p_col_post", lang), _t("p_col_tr", lang), rows)
    )


def write_and_open(draft: Draft, html_text: str, open_browser: bool = True) -> str:
    path = draft.path + ".preview.html"
    with open(path, "w", encoding="utf-8") as f:
        f.write(html_text)
    if open_browser:
        webbrowser.open("file://" + os.path.abspath(path))
    return path
