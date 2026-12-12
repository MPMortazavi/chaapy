# Changelog

## 0.2.2 — 2026-12-13

- `CallbackData` fields typed as `Enum` / `IntEnum` are packed by value and unpacked back to the member (before, `str(member)` was packed and could not be read back)

## 0.2.1 — 2026-12-13

Fixes found while testing against the real Chaapar server.

- `reply_to: 0` (not a reply) is now `None`, so `IsReply` / `message.is_reply` no longer match every message
- `message.caption` is `None` for a photo or file sent without a caption (the server sends `""`)
- `send_photo` with raw bytes picks the filename extension from the content (png/jpg/gif/webp), since the server checks that they match
- `send_document` with raw bytes now requires `document_name` with an extension, with a clear error instead of a server 400
- Passing a received message's `photo`/`document` (a server path) to `send_*` raises a clear error explaining it cannot be re-sent

## 0.2.0 — 2026-12-13

- `RedisStorage` for FSM (sync + async), optional extra `chaapar-bot[redis]`, with key prefix and TTLs
- `ChatActionSender`: keeps "typing…" (or any action) visible during long work, sync and async
- Preset filters: `IsPrivate`, `IsGroup`, `IsChannel`, `IsText`, `IsPhoto`, `IsDocument`, `IsLocation`, `IsCommand`, `IsReply`, `IsForwarded`, `IsEdited`, `HasLink`, `HasMention`, `FromUser`, `InChat`
- `ThrottlingMiddleware`: anti-flood with per-handler `flags={"throttling": ...}`, no extra dependencies
- MIT license

## 0.1.0 — 2026-12-12

First stable release.

- `Bot` (sync) and `AsyncBot` (async) covering all 21 Chaapar Bot API methods
- Typed objects bound to the bot (`message.answer`, `query.answer`, ...)
- aiogram-style `Dispatcher` / `Router`, filters (`F`, `Command`, `CommandStart`, `Text`, `Regexp`, `ChatTypeFilter`, `StateFilter`), typed `CallbackData`
- FSM with memory and JSON-file storages, three key strategies
- Inner/outer/update middlewares, error handlers, startup/shutdown hooks, dependency injection
- Keyboard builders validating Chaapar limits
- Long polling (async multi-bot, sync with worker threads), `skip_updates`
- Webhooks: aiohttp server and dependency-free WSGI app with `X-Chaapar-Secret` verification
- Automatic 429 handling, safe network retries
