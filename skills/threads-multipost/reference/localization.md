# Localization rules

Read this before writing the first draft in a session. Each account's `lang`, `country` and `timezone` come from `threads_multipost.py accounts`; the user's own rules in `<config>/rules.md` take precedence where they are more specific.

## One original, one localized version per account

- Write the original in the source account's language (`posts[0]`). Keep the user's wording; fix only spacing, punctuation and obvious typos, and list those fixes in `localize`.
- For every other target account, write a version in that account's language for that account's country. **Translate, do not transliterate**: natural text a native speaker in that country would post, with the same meaning and register as the original. The register (polite or casual) follows the user's rules in `rules.md`; without such a rule, keep the original's register.
- Use only facts the user gave. Localizing never adds claims, numbers, experiences or reactions.
- The preview page shows, for each account, the post to upload on the left and its meaning (`gloss`) and localization notes (`localize`) on the right, with the replies collapsed under each post. Fill those fields so the user can audit every account without reading its language.

## App names

Use the app's store name in that country (from the app table in `rules.md`, confirmed with the lookup below), wrapped in that language's customary quotation marks:

| Language | Quotes | Example |
|---|---|---|
| Korean (`ko`) | `'…'` | '예시 앱' |
| Japanese (`ja`) | `「…」` | 「サンプルアプリ」 |
| Traditional Chinese (`zh-Hant`) | `「…」` | 「範例應用」 |
| English (`en`) | `"…"` | "Example App" |
| Other languages | that language's usual convention | ask the user if unsure |

If the store name for a country is unknown, ask the user. Do not translate an app name yourself.

## Money

Convert amounts to the local currency of the account's country. Look up the exchange rate with a web search; if it cannot be confirmed, ask the user. Write the rate and its date in `localize` (format: `rate <YYYY-MM-DD>: 1 USD ≈ <amount> JPY`).

## Dates and times

- Use each account's local date and time (its `timezone`) at the planned posting moment, in `local_time` and in the text.
- When an account's local date differs from the source account's (for example it is still the previous day there), replace relative words such as "today", "this month" or "last month" with explicit dates or month names ("December", "November 30"), and note the change in `localize`.

## "Links in the replies" line

Only for app promotion posts (the post's purpose is to get people to install an app) that have store-link replies: end the body with the local equivalent of "Links in the replies." (for example ko `링크는 댓글에`, ja `リンクはコメントに。`, zh-Hant `連結在留言。`, en `Links in the replies.`). Posts that only mention an app in passing do not get this line.

## localize line

One line per account, in the user's language, listing every non-literal change: app name and quotes, links, currency with rate date, date shifts, dropped or added phrases and why. The original gets a line too when anything was tidied.

## Store-link replies

Only for apps in the user's `rules.md` app table. Always two separate replies, App Store first, then Google Play (one reply with two links shows only one link card):

```
App Store: https://apps.apple.com/<country>/app/id<APPLE_ID>
Google Play: https://play.google.com/store/apps/details?id=<PACKAGE>&hl=<lang>
```

- `<country>` is the account's `country` in lowercase (`US` → `us`, `JP` → `jp`, `TW` → `tw`).
- `<lang>` is the account's language for Google Play: `en` → `en`, `ko` → `ko`, `ja` → `ja`, `zh-Hant` with country `TW` → `zh_TW`. For other languages use the language code; ask the user if unsure.
- The colon after `App Store` and `Google Play` is the half-width `:`.
- Before writing the draft, confirm the app exists in each account's country: `curl -s "https://itunes.apple.com/lookup?id=<APPLE_ID>&country=<country>"` must return `"resultCount":1`; its `trackName` is that country's store name. If it returns 0, leave out that account's App Store reply and tell the user.
- If the app has no Apple ID or no Play package in `rules.md`, leave that reply out.
