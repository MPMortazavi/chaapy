# Changelog

## 0.4.1 — 2026-12-16

### Added

- Banned members (Chaapar Bot API v4.48.2): `bot.get_chat_banned_members(chat_id, offset=None, limit=None)` (`getChatBannedMembers`, newest ban first, `limit` 1-200) for `Bot` and `AsyncBot`, and the `Chat.get_banned(offset=None, limit=None)` shortcut; types `ChatBannedMembers` (`chat_id`, `total`, `offset`, `limit`, `has_more`, `members`, `next_offset`) and `BannedMember` (`user`, `banned_by` (`None` for old bans), `banned_at`, `banned_at_time`); `User.is_bot`
- `BanResult.was_banned`: `unbanChatMember` tells whether the user was banned before the call (unbanning a user who is not banned also succeeds)
- Testing: `MockBot` keeps ban state: `banChatMember` / `unbanChatMember` update it (`unbanChatMember` returns `was_banned`) and `getChatBannedMembers` pages it newest first with `total` / `has_more` and the documented `limit` check; `MockBot.add_user()`, `add_banned()` and `is_banned()`; bot testers remember the senders of the updates they feed

## 0.4.0 — 2026-12-14

### Added

- Inline mode (Chaapar Bot API v4.45.0): `bot.answer_inline_query(inline_query_id, results, cache_time=None, is_personal=None, next_offset=None)` (`answerInlineQuery`, returns `True`) and the `InlineQuery.answer(...)` shortcut; types `InlineQuery` (`id`, `from_user`, `query`, `offset`, `chat_type`), `InlineQueryResultArticle` (`id`, `title`, `input_message_content`, `description`, `reply_markup`; a plain string is accepted as the message text) and `InputTextMessageContent`; `ChatType.SENDER`; `BotInfo.supports_inline_queries` from `getMe`
- `Update.inline_query` and `Update.channel_post` (a channel post has the shape of a message, `chat.type == "channel"`); `router.inline_query` and `router.channel_post` observers for polling and webhooks; `Update.EVENT_TYPES`
- `CallbackQuery.via_inline`: a press on a button of a message sent via inline mode (`message.chat.id == 0`). `Message.is_inline`; the chat shortcuts of such a message (`edit_text`, `delete`, `answer`, `reply`, `forward`, ...) raise the new `InlineMessageError` locally instead of calling the server; `Update.chat` / `event_chat` is `None` for it, so FSM state and per-chat ordering use the user
- Groups and channels (v4.44.0): `Message.e2ee`; `getChat` `bot_rights` (`BotRights`, nine `can_*` flags), `privacy_mode` and `e2ee`
- Filters: `Text` and `Regexp` match an inline query's text; `ChatTypeFilter` (and `IsPrivate` / `IsGroup` / `IsChannel`) checks an inline query's `chat_type` and never matches a `via_inline` press
- Testing: `MockBot` records `answerInlineQuery` and checks its documented limits (50 results, unique 1-64 byte ids, title 128, description 256, message text 4096, `cache_time` up to 3600, `next_offset` up to 64 bytes); `MockBot(supports_inline_queries=True)`; `MockBot.add_chat()` answers `getChat` with `bot_rights`, `privacy_mode` and `e2ee` (bot testers add the groups and channels of the updates they feed); `UpdateFactory.inline_query()`, `channel_post()`, `callback(via_inline=True)`, `as_channel_post()` and the `e2ee` message field; `BotTester.send_inline_query()` / `send_channel_post()`; `FeedResult.inline_answer` / `inline_results`; `CallRecord.shown_markup`
- Documentation: inline mode and bots in groups and channels guides

### Fixed

- Testing: an `editMessage` without `reply_markup` no longer removes the buttons in `MockBot` (`last_message`, `CallRecord.message`, `press_button`); like the real server, the message keeps its keyboard, and a new `reply_markup` replaces it

### Changed

- `EncryptedChatError` (409) and `EncryptedMessageError` (422) descriptions follow the current API reference; E2EE group messages now arrive decrypted with `e2ee: true` (`text_encrypted` is always `false`)
- `MockBot` `getMe` results include `supports_inline_queries`, and callback updates from `UpdateFactory` include `via_inline`, like the server

## 0.3.2 — 2026-12-13

### Added

- Files (Chaapar Bot API update of 2026-12-13): file objects on messages (`photo_file`, `document_file`, `video`, `voice`, `audio`, album `media`) as `File` / `PhotoFile` / `DocumentFile` / `Video` / `Voice` / `Audio` / `MediaItem` with `file_id`, `file_unique_id`, `file_size`, `mime_type`, `width` / `height`, `file_name`, `duration`; `Message.media_type`, `Message.file`; `ContentType.ALBUM`
- `bot.get_file(file_id)` (`getFile`) and `bot.download(file, destination=None)` for `Bot` and `AsyncBot`: downloads through `/bot-api/file/<file_path>` with the token in an `Authorization: Bearer` header, to `bytes`, a path (a directory gets the file's own name; no partial file is left on errors) or a binary stream; 429 and connection errors are retried like other calls; shortcuts `File.download()` and `Message.download()`
- `send_photo` / `send_document` (and `answer_photo`, `reply_document`, ...) accept a `file_id`, a `File` object or a public `http(s)://` URL and send it without uploading; a photo `File` passed to `send_document` (or the other way round) gives a clear error
- Testing: `MockBot` / `AsyncMockBot` answer `getFile` and `download` offline (recorded as `getFile` / `downloadFile` calls), return `photo_file` / `document_file` / `caption` for sends like the server, accept sends by `file_id` or URL (a file sent again gets a new `file_id` with the same `file_unique_id`, as on the real server) and check photo/document `file_id` mix-ups; `add_file()` sets what a download returns; `UpdateFactory` builds photos and documents with file objects plus `video()`, `voice()`, `audio()`, `album()`; `tester.send_photo(content=...)` / `send_document(content=...)`
- `chaapar.i18n`: `I18n` catalogs from JSON files, dicts or gettext `.mo` files (stdlib only), nested keys, plural forms with built-in rules (fa, en, ar, ru, fr, ...) and `plural_rules=`, fallback to the default locale (`fa`) and then the key, safe formatting; `I18nMiddleware` / `i18n.setup(dp, resolver=...)` injects `i18n`, `locale` and `_` (with `_.plural`); global `gettext`/`_`, `ngettext`, lazy `lazy_gettext`/`__` and `lazy_ngettext`; `set_locale(state, ...)` / `get_locale(state)` keep the user's choice in its own storage record (survives `state.clear()`, works with every storage); `i18n.filter(*keys)` matches a text in any locale with Persian/Arabic-aware normalisation (`normalize_text`)
- Keyboards: `chaapar.utils.Pagination` (items → pages with prev/next/first/last and a counter via `PageCallback`, `total=` for database paging, stale page numbers clamped, row and 64-byte limits checked up front) and `chaapar.utils.Menu`, a code-defined multi-level inline menu that is a `Router`: submenus, action buttons (`menu.action()` / `@menu.on_action()`), url buttons and links, a stateless back stack kept in the callback data, a structure fingerprint that detects outdated menus and shows the current one, automatic callback answers
- Keyboard buttons accept non-`str` texts (e.g. lazy translations) and convert them to `str`
- `chaapar.utils.broadcast()` / `Broadcast`: send to many chats with a global rate cap and concurrency (threads for `Bot`, tasks for `AsyncBot`), honours 429 `retry_after` by pausing every worker, stops on a daily limit, per-chat results (`ok` / `forbidden` / `failed` / `not_sent` / `skipped`; 403 is never retried), resumable with `skip=` and the per-chat `on_result` callback, cancellable from any thread, throttled progress callback, `send=` for any API call
- `chaapar.utils.ErrorReporter`: opt-in outer middleware for `dp.errors` that sends a concise report (error, user/chat/text, end of the traceback) to admin chats; only unhandled errors by default (`report_handled=True` for all), `ignore=[...]` (rate-limit errors are never reported), per-error dedup with repeat count, per-minute cap, always within 4000 characters; `report(bot, exc)` for manual use; sync and async
- Auto commands: `Command(..., description=...)` / `CommandStart(description=...)` (or the handler flag `flags={"description": ...}`) and `chaapar.utils.collect_commands(router)` / `setup_auto_commands(dp)` to publish the command list with `setMyCommands` on startup (opt-in; reads `getMyCommands` first and writes only when the list changed; validated against the server's rules, max 20, aliases and regex commands skipped)

### Fixed

- Updates of the same chat are processed one after another, in the order received, while different chats still run concurrently: async polling with `handle_as_tasks=True` (the default), the aiohttp webhook in the background, sync `run_polling(..., workers=N)` and the WSGI app. Before, two quick messages of one chat could race on the FSM state
- `ThrottlingMiddleware` (as an inner middleware) no longer counts the same event twice when a handler raises `SkipHandler` and the next matching handler runs
- Sync multi-bot `run_polling(bot1, bot2, ...)`: startup/shutdown hooks run once with every bot (like async mode), the shared FSM storage is closed only after every polling thread stopped, and a fatal error in one thread (e.g. `Unauthorized`) stops the other bots and is re-raised from `run_polling` instead of being lost in the thread
- `run_polling` refuses to start while polling is already running (sync mode too)

### Changed

- `Message.caption` is now a field read from the server's `caption` (it was derived from `text`); payloads without it still get the caption from `text`. An empty `text` or `caption` is always `None`, as documented
- Passing a received message's string `photo` / `document` (a path on the Chaapar server) to `send_*` still raises `FileNotFoundError`, now pointing to the `file_id`
- `to_input_file()` no longer says URLs are unsupported: URLs are sent as-is by `send_photo` / `send_document`
- The README no longer says that sending by URL is unsupported; package summary and comments describe the library on its own terms
- Old changelog entries corrected: the 0.3.0 "Fixed" items were not part of the 0.3.0 release and are listed here; the Redis extra is `chaapy[redis]`

## 0.3.1 — 2026-12-13

- The project is now published on PyPI as `chaapy` (`pip install chaapy`); the import package is still `chaapar`. Repository moved to github.com/MPMortazavi/chaapy
- Releases are published to PyPI automatically from tags

## 0.3.0 — 2026-12-13

- New `chaapy` command (also `chaapar`, or `python -m chaapar`): `chaapy new mybot [--async]` creates a ready-to-run bot project with a passing test; `chaapy version`

- New `chaapar.testing` toolkit for testing bots offline, without a token or network (no new dependencies; pytest is not needed to import it)
  - `MockBot` / `AsyncMockBot`: real `Bot` / `AsyncBot` subclasses that record every API call (`calls`, `calls_of()`, `last_call()`, `last_message`) and answer with the documented result shapes (incrementing `message_id`, configurable `getMe`, webhook and command list kept in memory)
  - `queue_response()`, `queue_error()` and `set_response()` to fake results and server errors (e.g. 403, 429); queued 429s are raised by default, or retried without sleeping with `retry_on_rate_limit=True`
  - Server-like `BadRequest` for documented limits (empty or > 4000 char text, callback answer > 200, bad chat action / ttl, invalid command list); `validate=False` turns it off. Results are minimal by default, exactly like the real server (send/edit return only `message_id` and `chat_id`); `minimal_results=False` adds `date` and `text` for convenience
  - `UpdateFactory`: text, command, photo, document, location, edited message and callback query updates for private chats or groups, with configurable user/chat ids
  - `BotTester` / `AsyncBotTester`: feed updates through a `Dispatcher` (middlewares, filters, FSM, error handlers) with `send_text()`, `send_command()`, `send_callback()`, `press_button()`... and inspect the `FeedResult` (`text`, `messages`, `calls`, `callback_answer`, `handled`) and the FSM (`get_state()`, `get_data()`, `set_state()`)
  - Optional pytest fixtures in `chaapar.testing.pytest_plugin` (`pytest_plugins = ["chaapar.testing.pytest_plugin"]`)
- README section «تست کردن ربات»

## 0.2.3 — 2026-12-13

Bug fixes from two full code reviews.

- Outer middlewares now wrap handlers in sub-routers, and inner middlewares and router filters are inherited by sub-routers. Router-level filters now guard their sub-routers
- Middleware `data` no longer leaks between sibling routers
- `ThrottlingMiddleware` cancels the handler properly; `CancelHandler` inside error handlers no longer escapes
- Magic filter `.as_()` works with `&` / `|`; `CallbackDataFilter` is a real `Filter`; handler signature cache works with partials
- Webhooks: secret compared as UTF-8 bytes, non-object JSON gets 400, WSGI `getMe` is thread-safe
- Nameless stream uploads work; `send_document` asks for `document_name` when the stream has no name
- A malformed update no longer stops polling forever (it is skipped and logged)
- 429 falls back to the `Retry-After` header; error parsing is robust to odd `retry_after` / `error_code` / `parameters`
- Shutdown hooks no longer run when startup never ran (e.g. bad token)
- `JSONFileStorage`: unserialisable data is rejected without breaking later saves, memory matches disk, safe temp files
- `ReplyKeyboardMarkup(keyboard=[["text"]])` built directly sends proper buttons
- README examples fixed so every snippet runs

Upgrade notes:
- A middleware registered on both the dispatcher and a sub-router now runs twice for that sub-router's handlers; register it once
- Nested `StatesGroup` states are now named `"Parent.Child:state"`, so saved states of nested groups from older versions will not match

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

- `RedisStorage` for FSM (sync + async), optional extra `chaapy[redis]`, with key prefix and TTLs
- `ChatActionSender`: keeps "typing…" (or any action) visible during long work, sync and async
- Preset filters: `IsPrivate`, `IsGroup`, `IsChannel`, `IsText`, `IsPhoto`, `IsDocument`, `IsLocation`, `IsCommand`, `IsReply`, `IsForwarded`, `IsEdited`, `HasLink`, `HasMention`, `FromUser`, `InChat`
- `ThrottlingMiddleware`: anti-flood with per-handler `flags={"throttling": ...}`, no extra dependencies
- MIT license

## 0.1.0 — 2026-12-12

First stable release.

- `Bot` (sync) and `AsyncBot` (async) covering all 21 Chaapar Bot API methods
- Typed objects bound to the bot (`message.answer`, `query.answer`, ...)
- `Dispatcher` / `Router`, filters (`F`, `Command`, `CommandStart`, `Text`, `Regexp`, `ChatTypeFilter`, `StateFilter`), typed `CallbackData`
- FSM with memory and JSON-file storages, three key strategies
- Inner/outer/update middlewares, error handlers, startup/shutdown hooks, dependency injection
- Keyboard builders validating Chaapar limits
- Long polling (async multi-bot, sync with worker threads), `skip_updates`
- Webhooks: aiohttp server and dependency-free WSGI app with `X-Chaapar-Secret` verification
- Automatic 429 handling, safe network retries
