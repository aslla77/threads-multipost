# First-time setup

Read this when `doctor` or `accounts` says `No accounts connected. Run: guide`. `threads_multipost.py` means the full CLI command from SKILL.md.

Every user needs their own Meta developer app. There is no shared app and no server: tokens stay in `<config>/accounts.json` on the user's computer.

## Choose a mode

Ask the user which they prefer:

- **(a) Together in Chrome** (Claude Code with Chrome only). You open each Meta page, read it, and tell the user what to click. Use this only when Chrome tools are available in this session.
- **(b) On their own with the guide page.** Run `threads_multipost.py guide` in the background and give the user the printed `Guide page:` URL. The page shows the same steps below in English, Korean, Traditional Chinese or Japanese (`--lang en|ko|zh-Hant|ja`; by default it follows the source account's language, else English). Stay available for questions; stop the process when they are done.

In both modes the user types passwords, completes human checks, accepts terms and presses final confirm buttons. In mode (a), stop reading or capturing the screen before a token or secret appears.

## Steps

Steps 1–4 once per Meta app. Steps 5–10 for each Threads account.

1. Go to https://developers.facebook.com/ and create or sign in to a Meta developer account.
2. Create an app (My Apps → Create app).
3. Choose the use case **Access the Threads API**.
4. Add these permissions to the use case: `threads_basic`, `threads_content_publish`, `threads_manage_replies`.
5. Invite the Threads account as a tester: App roles → Add People → Threads Tester.
6. Accept the invite on the phone: Threads app → Settings → Account → Website permissions → Invites.
7. **Before generating each token, switch the Threads login in Chrome to that account.** The token is created for the account logged in to Chrome. If it differs, error 1349245 appears: switch the login and generate again.
8. Generate the token: Use cases → Customize → Settings → User Token Generator → Generate access token. The generator gives a long-lived token (about 60 days); no app secret is needed.
9. Run `threads_multipost.py connect` in the background and give the user the printed `Token page:` URL. On that page the user enters:
   - Alias: a short name they choose (for example `kr`, `jp`, `en`).
   - Threads app ID: App settings → Basic → Threads app ID (digits only).
   - Access token: pasted from the token generator. Never in chat.
   - App secret: leave empty for a generator token.
   - Profile (optional on the page, required before posting): language (`en`, `ko`, `ja`, `zh-Hant`, or another code), country (two letters, e.g. `US`), time zone (IANA name, e.g. `America/New_York`), and whether this is the source account (checking that box needs the profile filled; leaving it unchecked keeps the current mark).
   Wait for `Connected: @handle (...)` or `Failed: ...` in the process output. The page then offers "Add another account". Stop the process when the user has added all accounts.
10. Run `threads_multipost.py doctor` and fix every `[fix]` line.

To add another account later, repeat from step 5 and switch the Chrome login again (step 7).

**Create new accounts slowly.** Do not create many Threads or Instagram accounts in one day: Meta's Spam policy covers creating accounts "at very high frequencies" and Meta may restrict accounts when other spam signals are present (https://transparency.meta.com/policies/community-standards/spam/). Meta publishes no exact number; spread new language accounts over several days.

## After the accounts are connected

- Profiles: for any account `doctor` reports as `profile missing`, ask the user and run `threads_multipost.py account set <alias> --lang <code> --country <CC> --tz <IANA>`. Add `--source` to the one account where the original text goes (setting it moves the mark from any other account and moves that account to the front of the default targets). `account set` without `--source` keeps the current mark; `--no-source` removes it.
- Default targets: ask once which accounts "post this" should go to, then run `threads_multipost.py targets set <alias...>`. The source account is moved to the front.
- Page language: the guide, connect and preview pages follow the source account's language (`en`, `ko`, `zh-Hant` or `ja`, else English). To choose one, run `threads_multipost.py ui-lang set <en|ko|zh-Hant|ja>`; `threads_multipost.py ui-lang show` prints the setting (`auto (<lang>)` when none is set).
- `rules.md`: `doctor` creates `<config>/rules.md` with an empty template. Offer to fill it with the user's writing rules (tone, things to avoid, a "links in the replies" habit) and, if they promote apps, the app table: name per country, Apple ID, Google Play package. Write only what the user tells you.
- Run `threads_multipost.py doctor` once more. It should print only `[ok]` lines.

## Common problems

- Error 1349245 when generating or saving a token: Chrome is logged in to a different Threads account than intended (step 7).
- The tester invite does not appear on the phone: it is under Threads app → Settings → Account → Website permissions → Invites, and the invite must have been sent to that exact Threads account.
- `token rejected — reconnect: connect`: generate a new token (steps 7–8) and save it with `connect` under the same alias.
- `cloudflared not found`: needed only for local media files (`media.path`). Install it (`brew install cloudflared` on macOS with Homebrew, or the link `doctor` prints), or use `media.url` with an already public `https://` address.
