# Changelog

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
