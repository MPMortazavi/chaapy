import json
import struct

import pytest

from chaapar import Dispatcher, F, ReplyKeyboardBuilder
from chaapar.filters import Command
from chaapar.fsm import JSONFileStorage
from chaapar.i18n import (
    I18n,
    LazyText,
    __,
    _,
    get_locale,
    gettext,
    lazy_ngettext,
    ngettext,
    normalize_text,
)
from chaapar.testing import AsyncBotTester, BotTester

FA = {"start": "سلام {name}!", "menu": {"settings": "⚙️ تنظیمات"}, "apples": "{n} سیب"}
EN = {"start": "Hello {name}!", "menu": {"settings": "⚙️ Settings"},
      "apples": {"one": "{n} apple", "other": "{n} apples"}, "only_en": "English only"}
AR = {"apples": {"zero": "لا تفاح", "one": "تفاحة", "two": "تفاحتان", "few": "{n} تفاحات",
                 "many": "{n} تفاحة", "other": "{n} تفاحة"}}


def make():
    return I18n({"fa": FA, "en": EN, "ar": AR}, default_locale="fa")


def test_lookup_fallback_and_format():
    i18n = make()
    assert i18n.locales == ("ar", "en", "fa")
    assert i18n.gettext("start", name="پارسا") == "سلام پارسا!"           # default locale
    assert i18n.gettext("start", locale="en-US", name="P") == "Hello P!"  # region falls back
    assert i18n.gettext("menu.settings", locale="en") == "⚙️ Settings"     # nested keys
    assert i18n.gettext("only_en", locale="fa") == "only_en"              # missing: the key itself
    assert i18n.gettext("start", locale="ar", name="x") == "سلام x!"      # missing in ar -> default fa
    assert i18n.gettext("start", locale="xx", name="y") == "سلام y!"      # unknown locale
    assert i18n.gettext("{oops} {name}", name="a") == "{oops} a"          # typo never crashes
    assert i18n.gettext("brace { only", name="a") == "brace { only"
    assert i18n.match_locale("EN_us") == "en" and i18n.match_locale("de") is None


@pytest.mark.parametrize("locale,n,expected", [
    ("en", 1, "1 apple"), ("en", 0, "0 apples"), ("en", 2, "2 apples"), ("en", 1.5, "1.5 apples"),
    ("fa", 5, "5 سیب"),
    ("ar", 0, "لا تفاح"), ("ar", 1, "تفاحة"), ("ar", 2, "تفاحتان"), ("ar", 5, "5 تفاحات"),
    ("ar", 11, "11 تفاحة"), ("ar", 100, "100 تفاحة"),
])
def test_plurals(locale, n, expected):
    assert make().ngettext("apples", "apples", n, locale=locale) == expected


def test_plural_rules_and_untranslated_plural():
    i18n = make()
    assert [i18n.plural_category(n, "ru") for n in (1, 2, 5, 11, 21, 22, 25)] == \
        ["one", "few", "many", "many", "one", "few", "many"]
    assert i18n.plural_category(0, "fa") == "one" and i18n.plural_category(1.5, "fa") == "other"
    assert i18n.plural_category(1.5, "fr") == "one" and i18n.plural_category(2, "fr") == "other"
    assert i18n.ngettext("{n} file", "{n} files", 1, locale="en") == "1 file"
    assert i18n.ngettext("{n} file", "{n} files", 3, locale="en") == "3 files"
    custom = I18n({"xx": {"k": {"one": "single", "other": "many"}}}, plural_rules={"xx": lambda n: "other"})
    assert custom.ngettext("k", "k", 1, locale="xx") == "many"
    listed = I18n({"en": {"k": ["{n} cat", "{n} cats"]}})
    assert listed.ngettext("k", "k", 1, locale="en") == "1 cat" and listed.ngettext("k", "k", 2, locale="en") == "2 cats"


def test_json_directory(tmp_path):
    (tmp_path / "fa.json").write_text(json.dumps(FA, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "en.json").write_text(json.dumps(EN), encoding="utf-8")
    (tmp_path / "notes.txt").write_text("ignored")
    i18n = I18n(tmp_path)
    assert i18n.locales == ("en", "fa") and i18n.gettext("menu.settings", locale="en") == "⚙️ Settings"
    (tmp_path / "bad.json").write_text("[1]")
    with pytest.raises(ValueError):
        I18n(tmp_path)
    with pytest.raises(FileNotFoundError):
        I18n(tmp_path / "missing")
    with pytest.raises(ValueError):
        I18n({"fa": {"x": 1}})


def _write_mo(path, messages, plural_forms="nplurals=2; plural=(n != 1);"):
    """Minimal GNU .mo writer (stdlib has a reader only)."""
    entries = {"": f"Content-Type: text/plain; charset=UTF-8\nPlural-Forms: {plural_forms}\n"}
    entries.update(messages)
    keys = sorted(entries)
    ids = b"".join(k.encode() + b"\0" for k in keys)
    strs = b"".join(entries[k].encode() + b"\0" for k in keys)
    n = len(keys)
    key_start = 7 * 4 + 16 * n
    value_start = key_start + len(ids)
    koffsets, voffsets = [], []
    pos = 0
    for k in keys:
        koffsets += [len(k.encode()), key_start + pos]
        pos += len(k.encode()) + 1
    pos = 0
    for k in keys:
        voffsets += [len(entries[k].encode()), value_start + pos]
        pos += len(entries[k].encode()) + 1
    header = struct.pack("Iiiiiii", 0x950412de, 0, n, 7 * 4, 7 * 4 + n * 8, 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + struct.pack(f"{2 * n}i", *koffsets) + struct.pack(f"{2 * n}i", *voffsets) + ids + strs)


def test_gettext_mo_files(tmp_path):
    _write_mo(tmp_path / "en" / "LC_MESSAGES" / "messages.mo",
              {"سلام": "Hello", "{n} پیام\0{n} پیام‌ها": "{n} message\0{n} messages"})
    i18n = I18n(tmp_path, default_locale="fa")
    assert i18n.locales == ("en", "fa")
    assert i18n.gettext("سلام", locale="en") == "Hello"
    assert i18n.ngettext("{n} پیام", "{n} پیام‌ها", 1, locale="en") == "1 message"
    assert i18n.ngettext("{n} پیام", "{n} پیام‌ها", 4, locale="en") == "4 messages"
    assert i18n.gettext("سلام") == "سلام"  # default locale: the text is the id


def test_normalize_text():
    assert normalize_text("  تنظيمات ") == normalize_text("تنظیمات")       # Arabic yeh
    assert normalize_text("كتاب") == normalize_text("کتاب")
    assert normalize_text("می\u200cخواهم") == normalize_text("میخواهم")
    assert normalize_text("صفحه ۱۲") == "صفحه 12" and normalize_text("SETTINGS") == "settings"
    assert normalize_text("a \n\t b") == "a b"


def test_lazy_text_outside_and_inside_context():
    i18n = make()
    lazy = i18n.lazy("menu.settings")
    assert str(lazy) == "⚙️ تنظیمات" and lazy == "⚙️ تنظیمات" and "تنظیمات" in lazy
    assert len(lazy) == len("⚙️ تنظیمات") and lazy + "!" == "⚙️ تنظیمات!" and lazy.startswith("⚙️")
    free = __("hello {x}", x=1)
    assert isinstance(free, LazyText) and str(free) == "hello 1"            # no I18n: the key
    assert gettext("plain {a}", a=2) == "plain 2" and ngettext("{n} x", "{n} xs", 2) == "2 xs"
    assert get_locale() is None and str(lazy_ngettext("{n} a", "{n} b", 1)) == "1 a"
    assert _ is gettext and repr(lazy) == "<LazyText 'menu.settings'>"


def _bot(i18n, asynchronous=False):
    dp = Dispatcher()
    i18n.setup(dp)
    settings = __("menu.settings")
    if asynchronous:
        @dp.message(Command("start"))
        async def start(message, locale):
            kb = ReplyKeyboardBuilder()
            kb.button(text=settings)
            await message.answer(_("start", name=message.from_user.name) + f" [{locale}]",
                                 reply_markup=kb.as_markup())

        @dp.message(Command("lang"))
        async def lang(message, state, command, i18n):
            await i18n.set_locale(state, command.args)
            await message.answer(_("start", name="!"))

        @dp.message(i18n.filter("menu.settings"))
        async def open_settings(message, i18n_key, _):
            await message.answer(f"{i18n_key}: {_('menu.settings')}")
    else:
        @dp.message(Command("start"))
        def start(message, locale):
            kb = ReplyKeyboardBuilder()
            kb.button(text=settings)                       # lazy button text
            message.answer(_("start", name=message.from_user.name) + f" [{locale}]", reply_markup=kb.as_markup())

        @dp.message(Command("lang"))
        def lang(message, state, command, i18n):
            i18n.set_locale(state, command.args)
            message.answer(_("start", name="!"))           # already in the new language

        @dp.message(i18n.filter("menu.settings"))
        def open_settings(message, i18n_key, _):
            message.answer(f"{i18n_key}: {_('menu.settings')}")

        @dp.message(F.text == settings)                    # LazyText in a magic filter
        def never(message): ...

        @dp.message(Command("apples"))
        def apples(message, _):
            message.answer(_.plural("apples", "apples", int(message.get_args())))

        @dp.message(Command("clear"))
        def clear(message, state):
            state.clear()
            message.answer(gettext("start", name="?"))
    return dp


def test_flow_sync_default_switch_and_persistence(tmp_path):
    i18n = make()
    dp = _bot(i18n)
    tester = BotTester(dp)
    first = tester.send_text("/start")
    assert first.text == "سلام User! [fa]"
    assert first.calls[0].params["reply_markup"]["keyboard"][0][0]["text"] == "⚙️ تنظیمات"
    assert tester.send_text("/lang en").text == "Hello !!"
    assert tester.send_text("/start").text == "Hello User! [en]"
    assert tester.send_text("/apples 1").text == "1 apple"
    assert tester.send_text("/apples 3").text == "3 apples"
    assert tester.send_text("/clear").text == "Hello ?!"          # state.clear() keeps the language
    # text from an old Persian keyboard still matches, typed with Arabic letters too
    assert tester.send_text("⚙️ تنظيمات").text == "menu.settings: ⚙️ Settings"
    assert tester.send_text("⚙️ settings ").text == "menu.settings: ⚙️ Settings"
    other_user = tester.send_text("/start", user_id=77)
    assert other_user.text == "سلام User! [fa]"                    # per user
    with pytest.raises(ValueError):
        tester.send_text("/lang de")                               # unknown locale


def test_locale_is_saved_in_any_storage(tmp_path):
    path = tmp_path / "fsm.json"
    i18n = make()
    dp = Dispatcher(storage=JSONFileStorage(str(path)))
    i18n.setup(dp)
    dp.message.register(lambda m, state: i18n.set_locale(state, "en"), Command("en"))
    dp.message.register(lambda m, locale: m.answer(locale), Command("which"))
    BotTester(dp).send_text("/en")
    dp2 = Dispatcher(storage=JSONFileStorage(str(path)))            # "restart"
    i18n.setup(dp2)
    dp2.message.register(lambda m, locale: m.answer(locale), Command("which"))
    assert BotTester(dp2).send_text("/which").text == "en"


async def test_flow_async():
    i18n = make()
    tester = AsyncBotTester(_bot(i18n, asynchronous=True))
    assert (await tester.send_text("/start")).text == "سلام User! [fa]"
    assert (await tester.send_text("/lang en-GB")).text == "Hello !!"
    assert (await tester.send_text("/start")).text == "Hello User! [en]"
    assert (await tester.send_text("⚙️ تنظیمات")).text == "menu.settings: ⚙️ Settings"
    ctx = tester.fsm_context()
    assert await i18n.get_locale(ctx) == "en"


def test_resolver_hook_and_error_handlers():
    i18n = make()
    dp = Dispatcher()
    i18n.setup(dp, resolver=lambda event, data: "en" if data["event_chat"].type == "group" else None)

    @dp.message()
    def boom(message):
        raise RuntimeError

    @dp.errors()
    def on_error(event, _, locale):
        event.update.message.answer(_("start", name="err") + locale)
        return True

    tester = BotTester(dp)
    assert tester.send_text("x", chat_type="group").text == "Hello err!en"
    assert tester.send_text("x").text == "سلام err!fa"


async def test_async_resolver():
    i18n = make()
    dp = Dispatcher()

    async def resolver(event, data):
        return "ar"

    i18n.setup(dp, resolver=resolver)

    @dp.message()
    async def h(message, locale):
        await message.answer(locale)

    assert (await AsyncBotTester(dp).send_text("x")).text == "ar"


def test_locale_does_not_leak_after_the_update():
    i18n = make()
    dp = _bot(i18n)
    tester = BotTester(dp)
    tester.send_text("/lang en")
    assert get_locale() is None and gettext("start", name="a") == "start"
    assert i18n.current_locale() == "fa"
