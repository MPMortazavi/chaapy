"""Translations for bots: ``_()`` / lazy texts, plurals, JSON or gettext ``.mo`` files.

>>> from chaapar.i18n import I18n, gettext as _, lazy_gettext as __
>>> i18n = I18n("locales", default_locale="fa")      # locales/fa.json, locales/en.json ...
>>> i18n.setup(dp)
>>> @dp.message(Command("start"))
... async def start(message):
...     await message.answer(_("Hello, {name}!", name=message.from_user.name))
>>> @dp.message(Command("en"))
... async def english(message, state):
...     await i18n.set_locale(state, "en")           # the user's choice is remembered

Chaapar does not send the user's language, so the locale is the user's saved
choice (see :meth:`I18n.set_locale`) or ``default_locale``. The choice is kept
in the dispatcher's FSM storage in its own per-user record, so ``state.clear()``
does not forget it. A ``resolver`` can pick the locale any other way.

JSON files map a message id to its text. A value can be a string, a dict of
plural forms (``{"one": "...", "other": "..."}``; also ``zero``/``two``/``few``/``many``)
or a nested dict, flattened with dots (``{"menu": {"title": ...}}`` -> ``"menu.title"``).
"""
from __future__ import annotations

import contextvars
import gettext as _gettext
import json
import os
import re
import unicodedata
from typing import Any, Awaitable, Callable, Dict, Iterable, Mapping, Optional, Tuple, Union

from .filters.base import Filter
from .fsm.storage import StorageKey
from .utils._maybe import drive, maybe_await

PLURAL_CATEGORIES = ("zero", "one", "two", "few", "many", "other")
LOCALE_KEY = "locale"

Resolver = Callable[[Any, Dict[str, Any]], Union[Optional[str], Awaitable[Optional[str]]]]
PluralRule = Callable[[Union[int, float]], str]

_current: "contextvars.ContextVar[Optional[Tuple[I18n, str]]]" = contextvars.ContextVar("chaapar_i18n", default=None)


# ---------------------------------------------------------------- plural rules
def _int(n: Union[int, float]) -> Optional[int]:
    return int(n) if float(n).is_integer() else None


def _one_if_1(n: Union[int, float]) -> str:
    return "one" if n == 1 else "other"


def _persian(n: Union[int, float]) -> str:  # CLDR fa/hi: i = 0 or n = 1
    return "one" if int(abs(n)) == 0 or n == 1 else "other"


def _french(n: Union[int, float]) -> str:  # CLDR fr: i = 0,1
    return "one" if int(abs(n)) in (0, 1) else "other"


def _arabic(n: Union[int, float]) -> str:
    i = _int(n)
    if i is None:
        return "other"
    if i == 0:
        return "zero"
    if i == 1:
        return "one"
    if i == 2:
        return "two"
    if 3 <= i % 100 <= 10:
        return "few"
    if 11 <= i % 100 <= 99:
        return "many"
    return "other"


def _east_slavic(n: Union[int, float]) -> str:
    i = _int(n)
    if i is None:
        return "other"
    if i % 10 == 1 and i % 100 != 11:
        return "one"
    if 2 <= i % 10 <= 4 and not 12 <= i % 100 <= 14:
        return "few"
    return "many"


def _no_plural(n: Union[int, float]) -> str:
    return "other"


PLURAL_RULES: Dict[str, PluralRule] = {
    "fa": _persian, "hi": _persian, "fr": _french,
    "ar": _arabic,
    "ru": _east_slavic, "uk": _east_slavic, "be": _east_slavic,
    "ja": _no_plural, "zh": _no_plural, "ko": _no_plural, "id": _no_plural, "th": _no_plural, "vi": _no_plural,
}
"""Plural category per language (others: ``one`` for exactly 1, else ``other``)."""


# ---------------------------------------------------------------- text normalisation
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ـ": None, "\u200c": None, "\u200d": None,
                          "\u200e": None, "\u200f": None, "\ufeff": None})
_SPACES = re.compile(r"\s+")


def normalize_text(text: Any) -> str:
    """Text as compared by :meth:`I18n.filter`: NFKC, Arabic ي/ك -> Persian ی/ک, no
    tatweel / zero-width / direction marks, Persian and Arabic digits -> 0-9,
    single spaces, trimmed, case-folded."""
    value = unicodedata.normalize("NFKC", str(text)).translate(_LETTERS).translate(_DIGITS)
    return _SPACES.sub(" ", value).strip().casefold()


class _SafeFormat(dict):
    def __missing__(self, key: str) -> str:  # a translator's typo never crashes the bot
        return "{" + key + "}"


def _format(text: str, fmt: Mapping[str, Any]) -> str:
    if not fmt:
        return text
    try:
        return text.format_map(_SafeFormat(fmt))
    except (ValueError, IndexError, AttributeError):  # stray braces, "{0}", "{a.b}" on a str...
        return text


# ---------------------------------------------------------------- catalogs
class _Catalog:
    def __init__(self, messages: Optional[Dict[str, Any]] = None,
                 translations: Optional[_gettext.NullTranslations] = None) -> None:
        self.messages = messages or {}
        self.translations = translations

    def get(self, key: str) -> Any:
        if key in self.messages:
            return self.messages[key]
        if self.translations is not None:
            value = self.translations.gettext(key)
            if value != key:
                return value
        return None


def _is_plural_dict(value: Mapping[str, Any]) -> bool:
    return bool(value) and all(k in PLURAL_CATEGORIES for k in value) and all(isinstance(v, str) for v in value.values())


def _flatten(data: Mapping[str, Any], prefix: str = "") -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in data.items():
        full = f"{prefix}{key}"
        if isinstance(value, Mapping) and not _is_plural_dict(value):
            out.update(_flatten(value, full + "."))
        elif isinstance(value, (str, list, tuple)) or isinstance(value, Mapping):
            out[full] = dict(value) if isinstance(value, Mapping) else value
        else:
            raise ValueError(f"translation {full!r} must be a string, a list or a dict, got {type(value).__name__}")
    return out


class I18n:
    """Translation catalogs plus locale handling.

    :param locales: a directory (``<locale>.json`` files and/or gettext
        ``<locale>/LC_MESSAGES/<domain>.mo``) or a dict ``{"fa": {...}, "en": {...}}``.
    :param default_locale: used when the user chose nothing (default ``"fa"``) and as the
        fallback when a text is missing in the user's locale.
    :param domain: gettext domain of ``.mo`` files.
    :param plural_rules: extra/overriding ``{"xx": rule(n) -> category}``.
    """

    def __init__(self, locales: Union[str, "os.PathLike[str]", Mapping[str, Mapping[str, Any]], None] = None, *,
                 default_locale: str = "fa", domain: str = "messages",
                 plural_rules: Optional[Mapping[str, PluralRule]] = None) -> None:
        self.default_locale = default_locale
        self.domain = domain
        self.plural_rules: Dict[str, PluralRule] = {**PLURAL_RULES, **(plural_rules or {})}
        self.catalogs: Dict[str, _Catalog] = {}
        if isinstance(locales, Mapping):
            for code, messages in locales.items():
                self.add(code, messages)
        elif locales is not None:
            self.load(os.fspath(locales))
        if default_locale not in self.catalogs:
            self.catalogs[default_locale] = _Catalog()  # texts are written in it: keys are the texts

    # -- loading ---------------------------------------------------------------
    def add(self, locale: str, messages: Mapping[str, Any]) -> None:
        """Add (or extend) a locale from a dict."""
        catalog = self.catalogs.setdefault(locale, _Catalog())
        catalog.messages.update(_flatten(messages))

    def load(self, path: str) -> None:
        """Load every ``<locale>.json`` and ``<locale>/LC_MESSAGES/<domain>.mo`` in ``path``."""
        if not os.path.isdir(path):
            raise FileNotFoundError(f"locales directory not found: {path}")
        for entry in sorted(os.listdir(path)):
            full = os.path.join(path, entry)
            if entry.endswith(".json") and os.path.isfile(full):
                with open(full, encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    raise ValueError(f"{full}: the top level must be an object")
                self.add(entry[:-5], data)
            elif os.path.isdir(full):
                mo = os.path.join(full, "LC_MESSAGES", f"{self.domain}.mo")
                if os.path.isfile(mo):
                    with open(mo, "rb") as f:
                        self.catalogs.setdefault(entry, _Catalog()).translations = _gettext.GNUTranslations(f)

    @property
    def locales(self) -> Tuple[str, ...]:
        """Available locales, sorted."""
        return tuple(sorted(self.catalogs))

    def match_locale(self, code: Optional[str]) -> Optional[str]:
        """The available locale for ``code`` (``"fa-IR"`` / ``"fa_IR"`` -> ``"fa"``) or ``None``."""
        if not code:
            return None
        code = str(code).strip()
        candidates = [code, code.replace("-", "_"), code.replace("_", "-")]
        lowered = {c.lower(): c for c in self.catalogs}
        for c in candidates:
            if c.lower() in lowered:
                return lowered[c.lower()]
        base = re.split(r"[-_]", code, maxsplit=1)[0].lower()
        return lowered.get(base)

    # -- translating -------------------------------------------------------------
    def current_locale(self) -> str:
        """Locale of the update being processed (``default_locale`` outside handlers)."""
        current = _current.get()
        return current[1] if current is not None and current[0] is self else self.default_locale

    def plural_category(self, n: Union[int, float], locale: Optional[str] = None) -> str:
        locale = locale or self.current_locale()
        base = re.split(r"[-_]", locale, maxsplit=1)[0].lower()
        rule = self.plural_rules.get(locale) or self.plural_rules.get(base) or _one_if_1
        return rule(n)

    def _lookup(self, key: str, locale: str) -> Tuple[Any, str]:
        for loc in dict.fromkeys((locale, self.default_locale)):
            catalog = self.catalogs.get(loc)
            if catalog is not None:
                value = catalog.get(key)
                if value is not None:
                    return value, loc
        return None, locale

    def gettext(self, key: str, locale: Optional[str] = None, **fmt: Any) -> str:
        """Translate ``key`` (falls back to ``default_locale``, then to ``key`` itself).

        Keyword arguments fill ``{placeholders}``; unknown placeholders are left as they are.
        """
        locale = self.match_locale(locale) or self.current_locale() if locale else self.current_locale()
        value, loc = self._lookup(key, locale)
        if value is None:
            text = key
        elif isinstance(value, str):
            text = value
        else:  # a plural entry used without a count: its "other"/"one" form
            text = self._pick(value, "other", loc) if isinstance(value, (dict, list, tuple)) else str(value)
        return _format(text, fmt)

    def ngettext(self, singular: str, plural: str, n: Union[int, float], locale: Optional[str] = None,
                 **fmt: Any) -> str:
        """Plural-aware translation; ``{n}`` is always available in the text.

        ``singular`` is the message id. Without a translation: ``singular`` for 1, else ``plural``.
        """
        locale = self.match_locale(locale) or self.current_locale() if locale else self.current_locale()
        fmt = {"n": n, **fmt}
        catalog = self.catalogs.get(locale)
        translations = catalog.translations if catalog is not None else None
        if translations is not None and singular not in catalog.messages:  # type: ignore[union-attr]
            text = translations.ngettext(singular, plural, int(n) if float(n).is_integer() else n)  # type: ignore[arg-type]
            if text not in (singular, plural) or locale == self.default_locale:
                return _format(text, fmt)
        value, loc = self._lookup(singular, locale)
        if value is None:
            text = singular if n == 1 else plural
        elif isinstance(value, str):
            text = value
        else:
            text = self._pick(value, self.plural_category(n, loc), loc)
        return _format(text, fmt)

    @staticmethod
    def _pick(value: Any, category: str, locale: str) -> str:
        if isinstance(value, dict):
            for c in (category, "other", "many", "one"):
                if c in value:
                    return value[c]
            return str(next(iter(value.values()), ""))
        items = list(value)
        if not items:
            return ""
        return str(items[0] if category == "one" or len(items) == 1 else items[1])

    def lazy(self, key: str, **fmt: Any) -> "LazyText":
        """A text translated when it is used (e.g. a module-level button text)."""
        return LazyText(key, fmt=fmt, i18n=self)

    def lazy_plural(self, singular: str, plural: str, n: Union[int, float], **fmt: Any) -> "LazyText":
        return LazyText(singular, plural=plural, n=n, fmt=fmt, i18n=self)

    def translations_of(self, key: str) -> Tuple[str, ...]:
        """``key`` translated into every locale (plus ``key`` itself), without duplicates."""
        out = [key]
        for locale in self.catalogs:
            out.append(self.gettext(key, locale=locale))
        return tuple(dict.fromkeys(out))

    def filter(self, *keys: str) -> Filter:
        """Matches a message whose text is one of these texts in *any* locale.

        Comparison uses :func:`normalize_text`, so ``"تنظیمات"`` typed with an Arabic
        keyboard, extra spaces or a different case still matches. Use it for reply
        keyboard buttons: an old keyboard in another language keeps working.
        Injects ``i18n_key`` (the matched key).
        """
        return _I18nTextFilter(self, keys)

    # -- the user's choice ---------------------------------------------------------
    @staticmethod
    def locale_key(state_key: StorageKey) -> StorageKey:
        """Storage record holding a user's locale: per user, separate from FSM data."""
        return StorageKey(state_key.bot_id, 0, state_key.user_id)

    def set_locale(self, state: Any, locale: str) -> Any:
        """Remember ``locale`` for the user of ``state`` and use it for the rest of this update.

        ``state`` is the handler's ``state`` (``FSMContext`` -> returns an awaitable,
        ``SyncFSMContext`` -> runs now). Raises ``ValueError`` for an unknown locale.
        Returns the locale that was stored.
        """
        matched = self.match_locale(locale)
        if matched is None:
            raise ValueError(f"unknown locale {locale!r}; available: {', '.join(self.locales)}")
        is_async = _is_async_state(state)

        def steps():  # type: ignore[no-untyped-def]
            storage, key = state.storage, self.locale_key(state.key)
            data = yield (storage.aget_data(key) if is_async else storage.get_data(key))
            data = dict(data or {})
            data[LOCALE_KEY] = matched
            yield (storage.aset_data(key, data) if is_async else storage.set_data(key, data))
            current = _current.get()
            if current is not None and current[0] is self:
                _current.set((self, matched))
            return matched

        return drive(steps(), is_async)

    def get_locale(self, state: Any) -> Any:
        """The user's saved locale, or ``default_locale`` (an awaitable for ``FSMContext``)."""
        is_async = _is_async_state(state)

        def steps():  # type: ignore[no-untyped-def]
            key = self.locale_key(state.key)
            data = yield (state.storage.aget_data(key) if is_async else state.storage.get_data(key))
            return self.match_locale((data or {}).get(LOCALE_KEY)) or self.default_locale

        return drive(steps(), is_async)

    def setup(self, dispatcher: Any, resolver: Optional[Resolver] = None) -> "I18nMiddleware":
        """Register :class:`I18nMiddleware` around every update of ``dispatcher``."""
        middleware = I18nMiddleware(self, resolver)
        dispatcher.update.outer_middleware(middleware)
        return middleware


def _is_async_state(state: Any) -> bool:
    from .fsm.context import FSMContext
    if state is None:
        raise ValueError("this update has no FSM context (no user or chat)")
    return isinstance(state, FSMContext)


class _I18nTextFilter(Filter):
    def __init__(self, i18n: I18n, keys: Iterable[str]) -> None:
        self.i18n = i18n
        self.keys = tuple(keys)
        if not self.keys:
            raise ValueError("I18n.filter() needs at least one key")
        self._index: Optional[Dict[str, str]] = None

    def _texts(self) -> Dict[str, str]:
        index: Dict[str, str] = {}
        for key in self.keys:
            for text in self.i18n.translations_of(key):
                index.setdefault(normalize_text(text), key)
        return index

    def __call__(self, event: Any, **data: Any) -> Any:
        text = getattr(event, "text", None)
        if not isinstance(text, str):
            return False
        key = self._texts().get(normalize_text(text))
        return {"i18n_key": key} if key is not None else False


class LazyText:
    """A translatable text resolved with the current update's locale when used.

    Works wherever a ``str`` is expected by the library (message texts, button texts,
    ``F.text == __("Menu")``) and with ``str()`` / f-strings.
    """

    __slots__ = ("key", "plural", "n", "fmt", "i18n")

    def __init__(self, key: str, *, plural: Optional[str] = None, n: Union[int, float, None] = None,
                 fmt: Optional[Dict[str, Any]] = None, i18n: Optional[I18n] = None) -> None:
        self.key = key
        self.plural = plural
        self.n = n
        self.fmt = fmt or {}
        self.i18n = i18n

    def __str__(self) -> str:
        i18n = self.i18n
        if i18n is None:
            current = _current.get()
            i18n = current[0] if current is not None else None
        if i18n is None:
            if self.plural is not None:
                return _format(self.key if self.n == 1 else self.plural, {"n": self.n, **self.fmt})
            return _format(self.key, self.fmt)
        if self.plural is not None:
            return i18n.ngettext(self.key, self.plural, self.n or 0, **self.fmt)
        return i18n.gettext(self.key, **self.fmt)

    def format(self, *args: Any, **kwargs: Any) -> str:
        return str(self).format(*args, **kwargs)

    def __repr__(self) -> str:
        return f"<LazyText {self.key!r}>"

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, LazyText):
            return str(self) == str(other)
        if isinstance(other, str):
            return str(self) == other
        return NotImplemented

    def __hash__(self) -> int:
        return hash(str(self))

    def __len__(self) -> int:
        return len(str(self))

    def __contains__(self, item: str) -> bool:
        return item in str(self)

    def __add__(self, other: Any) -> str:
        return str(self) + str(other)

    def __radd__(self, other: Any) -> str:
        return str(other) + str(self)

    def __getattr__(self, name: str) -> Any:  # .upper(), .startswith(), ...
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(str(self), name)


# ---------------------------------------------------------------- module-level helpers
def get_i18n() -> Optional[I18n]:
    """The :class:`I18n` of the update being processed (``None`` outside handlers)."""
    current = _current.get()
    return current[0] if current is not None else None


def get_locale() -> Optional[str]:
    """The locale of the update being processed (``None`` outside handlers)."""
    current = _current.get()
    return current[1] if current is not None else None


def gettext(key: str, **fmt: Any) -> str:
    """Translate with the current update's :class:`I18n` and locale (``key`` itself outside handlers)."""
    current = _current.get()
    if current is None:
        return _format(key, fmt)
    return current[0].gettext(key, locale=current[1], **fmt)


def ngettext(singular: str, plural: str, n: Union[int, float], **fmt: Any) -> str:
    current = _current.get()
    if current is None:
        return _format(singular if n == 1 else plural, {"n": n, **fmt})
    return current[0].ngettext(singular, plural, n, locale=current[1], **fmt)


def lazy_gettext(key: str, **fmt: Any) -> LazyText:
    """A :class:`LazyText` translated when used, with the I18n of that moment."""
    return LazyText(key, fmt=fmt)


def lazy_ngettext(singular: str, plural: str, n: Union[int, float], **fmt: Any) -> LazyText:
    return LazyText(singular, plural=plural, n=n, fmt=fmt)


_ = gettext
__ = lazy_gettext


class _BoundGettext:
    """Injected as ``_``: translates with the locale of its update, even in error handlers."""

    def __init__(self, i18n: I18n, locale: str) -> None:
        self.i18n = i18n
        self.locale = locale

    def _loc(self) -> str:
        current = _current.get()
        return current[1] if current is not None and current[0] is self.i18n else self.locale

    def __call__(self, key: str, **fmt: Any) -> str:
        return self.i18n.gettext(key, locale=self._loc(), **fmt)

    def plural(self, singular: str, plural: str, n: Union[int, float], **fmt: Any) -> str:
        return self.i18n.ngettext(singular, plural, n, locale=self._loc(), **fmt)


class I18nMiddleware:
    """Outer update middleware: picks the locale and makes ``_()`` use it.

    Injects ``i18n``, ``locale`` and ``_`` (``_("key")``, ``_.plural(s, p, n)``) into
    handlers. ``resolver(event, data)`` (sync or async) may return a locale; when it
    returns ``None`` (or there is no resolver) the user's saved choice is used, then
    ``default_locale``.
    """

    def __init__(self, i18n: I18n, resolver: Optional[Resolver] = None) -> None:
        self.i18n = i18n
        self.resolver = resolver

    async def resolve(self, event: Any, data: Dict[str, Any]) -> str:
        if self.resolver is not None:
            found = self.i18n.match_locale(await maybe_await(self.resolver(event, data)))
            if found:
                return found
        state = data.get("state")
        if state is not None and getattr(state, "key", None) is not None:
            key = self.i18n.locale_key(state.key)
            bot = data.get("bot")
            storage = state.storage
            saved = (await storage.aget_data(key)) if getattr(bot, "is_async", False) else storage.get_data(key)
            found = self.i18n.match_locale((saved or {}).get(LOCALE_KEY))
            if found:
                return found
        return self.i18n.default_locale

    async def __call__(self, handler: Callable[..., Any], event: Any, data: Dict[str, Any]) -> Any:
        locale = await self.resolve(event, data)
        data["i18n"] = self.i18n
        data["locale"] = locale
        data["_"] = _BoundGettext(self.i18n, locale)
        token = _current.set((self.i18n, locale))
        try:
            return await handler(event, data)
        finally:
            _current.reset(token)


__all__ = [
    "I18n", "I18nMiddleware", "LazyText", "normalize_text", "PLURAL_RULES",
    "gettext", "ngettext", "lazy_gettext", "lazy_ngettext", "get_i18n", "get_locale", "_", "__",
]
