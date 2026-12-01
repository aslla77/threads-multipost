# threads-multipost

[한국어](README.ko.md)

A Claude Code and Codex plugin for promotion accounts that run one Threads account per language, for example Korean, Traditional Chinese, Japanese and English. You write a post once; in one run it publishes one localized post to each of your language accounts (four accounts, four posts). The assistant adapts each version to its account (language, app names, currency, local dates), shows a preview page, and posts only after you approve it in chat.

**Unofficial, not affiliated with Meta; uses the official Threads API.**

![How it works: write once, preview, approve, one localized post per language account](assets/how-it-works-en.png)

## What it does

- Built for a set of language accounts that promote the same product or brand: one original in your source account's language, plus one translated and localized post per target account. Each account gets exactly one post per run.
- A local preview page: the post to upload on the left, its meaning and localization notes on the right, replies collapsed under each post.
- Posting only after explicit approval of that exact preview in chat. Edits after approval require a new preview and a new approval.
- Optional App Store and Google Play link replies for apps you list in your own rules file.
- Safeguards: no double posting to an account, a lock against parallel runs, tokens kept only on your computer and masked in output.

## Before you start: create accounts slowly

**Do not create many Threads (or Instagram) accounts in one day.** Meta's Spam policy covers creating accounts "manually or automatically, at very high frequencies", and Meta may restrict accounts that act at lower frequencies when other spam signals are present [1]. Meta does not publish an exact number, so spread new language accounts over several days and use each one normally before connecting it.

The same policy names repetitive content as a spam signal [1]. This is why every account gets its own localized version instead of a copy of the same text.

## Requirements

- macOS or Linux
- Python 3.10 or newer recommended (standard library only). Python 3.8 and 3.9 still work, but they no longer get security fixes; `doctor` shows a `[note]` line for them.
- [`cloudflared`](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/), needed to upload local image or video files
- Claude Code or Codex
- **Your own Meta developer app** with the Threads API use case. Each user creates their own app; there is no shared app or server.

## Install

### Claude Code

In a Claude Code session:

```
/plugin marketplace add aslla77/threads-multipost
/plugin install threads-multipost@threads-multipost
```

Or from your shell:

```
claude plugin marketplace add aslla77/threads-multipost
claude plugin install threads-multipost@threads-multipost
```

### Codex

```
codex plugin marketplace add aslla77/threads-multipost
codex plugin add threads-multipost@threads-multipost
```

You can also install it from `/plugins` in Codex CLI after adding the marketplace. Start a new session after installing.

## First-time setup

Ask the assistant to set up threads-multipost. It runs these steps with you:

1. `doctor` checks Python, `cloudflared`, the config folder and your accounts, and prints a `[fix]` line for each thing to do.
2. `guide` opens a local setup page (English, Korean, Traditional Chinese or Japanese): create a Meta app, choose "Access the Threads API", add the permissions `threads_basic`, `threads_content_publish` and `threads_manage_replies`, invite your Threads account as a tester and accept it in the Threads app, then generate a token. In Claude Code with Chrome, the assistant can walk you through the Meta pages instead.
3. `connect` opens a local page (127.0.0.1 only) where you paste the app ID and token and set the account's language, country and time zone. Never paste a token into the chat. If the browser offers to save the token as a password, decline.
4. `doctor` again, until it prints no `[fix]` line. Then choose your default target accounts.

**Switch the Threads login in Chrome to each account before generating its token.** The token belongs to the account logged in to Chrome.

The CLI is `skills/threads-multipost/scripts/threads_multipost.py` inside the installed plugin; the assistant runs it for you. Settings live in `~/.config/threads-multipost/` (or the folder in `THREADS_MULTIPOST_HOME`): `accounts.json` (tokens, permissions 600), `rules.md` (your writing rules and app table) and drafts.

## Usage example

> **You:** Post this to my four language accounts: "I finished my first 10K run today. Next goal: a half marathon in spring."
>
> **Assistant:** writes a draft with the original for your source account and a localized version for each default target account, runs the checks, opens the preview and lists the accounts it will post to.
>
> **You:** Post it.
>
> **Assistant:** posts to every account and reports each permalink.

![Preview page: each account's post next to its meaning](assets/preview-en.png)

Any change you ask for after the preview produces a new preview and needs a new approval.

Keep `post --confirm` and `reply` out of your auto-allowed commands, so the permission prompt stays as a second check before anything is posted.

## Media and Cloudflare Quick Tunnel

The Threads API fetches media from a public URL. For a local file (`media.path` in the draft), the CLI opens a temporary Cloudflare Quick Tunnel during posting that serves only that draft's files, and closes it afterwards.

Cloudflare says: "Quick Tunnels are for testing and development." They have no uptime guarantee. For production use, Cloudflare recommends a named Cloudflare Tunnel, which needs your own domain on Cloudflare. If you already host your media at a public `https://` address (a named tunnel, your own server or storage), put that address in `media.url` instead; no tunnel is opened for it.

The approval covers the draft text, the content of each local media file (a changed file needs a new preview) and the account behind each alias. It cannot cover what a `media.url` address serves: use an address you control and do not change its content between approving and posting.

## Run the tests

```
PYTHONPATH=skills/threads-multipost/scripts python3 -W error -m unittest discover -s tests -p 'test_*.py'
```

## License

MIT. See [LICENSE](LICENSE).

## References

- [1] Meta Transparency Center, Spam policy: https://transparency.meta.com/policies/community-standards/spam/
- Threads API: https://developers.facebook.com/docs/threads
- Cloudflare Quick Tunnels: https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/
- Cloudflare Tunnel (remotely managed): https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel/
- Claude Code plugin marketplaces: https://code.claude.com/docs/en/plugin-marketplaces
- Codex plugins: https://developers.openai.com/codex/plugins/build/
