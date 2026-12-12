import pytest

from chaapar import Dispatcher, InlineKeyboardBuilder
from chaapar.filters import CallbackData, Command
from chaapar.testing import AsyncBotTester, BotTester
from chaapar.types import InlineKeyboardButton
from chaapar.utils import Menu, Pagination


class Item(CallbackData, prefix="it"):
    id: int


ITEMS = [f"کالا {i}" for i in range(1, 13)]  # 12 items


def _texts(markup):
    return [[b.text for b in row] for row in markup.inline_keyboard]


# ---------------------------------------------------------------- pagination
def test_pages_slices_and_clamp():
    p = Pagination("prod", per_page=5)
    assert p.page_count(0) == 1 and p.page_count(5) == 1 and p.page_count(12) == 3
    assert p.slice(ITEMS, 0) == ITEMS[:5] and p.slice(ITEMS, 2) == ITEMS[10:]
    assert p.slice(ITEMS, 99) == ITEMS[10:] and p.slice(ITEMS, -3) == ITEMS[:5]  # stale page numbers
    assert p.clamp(7, 12) == 2


def test_keyboard_layout_and_navigation():
    p = Pagination("prod", per_page=5, columns=2, first_text="⏮", last_text="⏭")
    kb = p.keyboard(ITEMS, 1, button=lambda t: (t, Item(id=ITEMS.index(t))))
    markup = kb.as_markup()
    assert _texts(markup) == [["کالا 6", "کالا 7"], ["کالا 8", "کالا 9"], ["کالا 10"],
                              ["⏮", "«", "2/3", "»", "⏭"]]
    nav = markup.inline_keyboard[-1]
    assert [b.callback_data for b in nav] == ["pg:prod:0", "pg:prod:0", "pg:prod:1", "pg:prod:2", "pg:prod:2"]
    assert markup.inline_keyboard[0][0].callback_data == "it:5"
    first = _texts(p.keyboard(ITEMS, 0, button=lambda t: (t, "x")).as_markup())[-1]
    assert first == ["1/3", "»", "⏭"]                     # no prev/first on page 1
    single = p.keyboard(ITEMS[:3], 0, button=lambda t: (t, "x")).as_markup()
    assert len(single.inline_keyboard) == 2                 # 3 items in 2 rows, no navigation


def test_wrap_counter_off_and_total_mode():
    p = Pagination("p", per_page=4, counter=None, wrap=True)
    nav = p.nav_buttons(0, 12)
    assert [(b.text, b.callback_data) for b in nav] == [("«", "pg:p:2"), ("»", "pg:p:1")]
    # items already sliced by a DB query: total gives the page count
    kb = p.keyboard(["a", "b", "c", "d"], 2, button=lambda t: (t, t), total=12)
    assert _texts(kb.as_markup())[-1] == ["«", "»"]
    url = p.keyboard(["سایت"], 0, button=lambda t: (t, "https://example.com")).as_markup()
    assert url.inline_keyboard[0][0].url == "https://example.com"


def test_keyboard_extends_a_builder():
    p = Pagination("p", per_page=2)
    kb = InlineKeyboardBuilder()
    kb.button(text="🔍 جستجو", callback_data="search")
    p.keyboard(ITEMS, 0, button=lambda t: InlineKeyboardButton(text=t, callback_data="x"), builder=kb)
    kb.row(InlineKeyboardButton(text="بستن", callback_data="close"))
    assert _texts(kb.as_markup())[0] == ["🔍 جستجو"] and _texts(kb.as_markup())[-1] == ["بستن"]


def test_limits_are_validated():
    with pytest.raises(ValueError, match="rows"):
        Pagination("p", per_page=8)                         # 8 item rows + nav > 8
    Pagination("p", per_page=14, columns=2)                 # 7 rows + nav = 8: fine
    with pytest.raises(ValueError):
        Pagination("p", columns=9)
    with pytest.raises(ValueError):
        Pagination("a:b")
    with pytest.raises(ValueError):
        Pagination("x" * 60)                                # callback data over 64 bytes
    with pytest.raises(ValueError):
        Pagination("p", per_page=0)


def _shop(asynchronous=False):
    dp = Dispatcher()
    pages = Pagination("shop", per_page=5)

    def kb(page):
        return pages.keyboard(ITEMS, page, button=lambda t: (t, Item(id=ITEMS.index(t)))).as_markup()

    if asynchronous:
        @dp.message(Command("shop"))
        async def shop(message):
            await message.answer("فروشگاه", reply_markup=kb(0))

        @dp.callback_query(pages.filter())
        async def turn(query, page):
            await query.message.edit_text(f"صفحه {pages.clamp(page, len(ITEMS)) + 1}", reply_markup=kb(page))
            await query.answer()
    else:
        @dp.message(Command("shop"))
        def shop(message):
            message.answer("فروشگاه", reply_markup=kb(0))

        @dp.callback_query(pages.filter())
        def turn(query, page):
            query.message.edit_text(f"صفحه {pages.clamp(page, len(ITEMS)) + 1}", reply_markup=kb(page))
            query.answer()
    return dp


def test_pagination_flow_sync():
    tester = BotTester(_shop())
    tester.send_text("/shop")
    result = tester.press_button("»")
    assert result.text == "صفحه 2" and result.callback_answer is not None
    assert [b["text"] for b in result.calls_of("editMessage")[0].inline_buttons()][:1] == ["کالا 6"]
    assert tester.press_button("»").text == "صفحه 3"
    assert tester.send_callback("pg:shop:42").text == "صفحه 3"  # stale page number clamped
    assert not tester.send_callback("pg:other:1").handled        # another pagination


async def test_pagination_flow_async():
    tester = AsyncBotTester(_shop(asynchronous=True))
    await tester.send_text("/shop")
    assert (await tester.press_button("»")).text == "صفحه 2"
    assert (await tester.press_button("«")).text == "صفحه 1"


# ---------------------------------------------------------------- menu
def _menu():
    menu = Menu("main", "منوی اصلی", home_text="🏠")
    settings = menu.submenu("set", "⚙️ تنظیمات", title="تنظیمات")
    lang = settings.submenu("lang", "🌐 زبان", title="انتخاب زبان", columns=2)
    lang.button("fa", "فارسی")
    lang.button("en", "English")
    menu.link(lang, "🌐 Language")                          # the same submenu from the root
    menu.button("about", "ℹ️ درباره ما")
    menu.url("سایت", "https://example.com")
    return menu


def test_menu_render_paths_and_callback_data():
    menu = _menu()
    assert menu.text() == "منوی اصلی"
    root = menu.markup()
    fp = menu.fingerprint
    assert len(fp) == 4
    assert _texts(root) == [["⚙️ تنظیمات"], ["🌐 Language"], ["ℹ️ درباره ما"], ["سایت"]]
    assert root.inline_keyboard[0][0].callback_data == f"mn:main:{fp}:set"
    assert root.inline_keyboard[3][0].url == "https://example.com"
    deep = menu.markup("set/lang")
    assert _texts(deep) == [["فارسی", "English"], ["« بازگشت", "🏠"]]
    assert deep.inline_keyboard[-1][0].callback_data == f"mn:main:{fp}:set"   # back = parent route
    assert menu.markup(("lang",)).inline_keyboard[-1][0].callback_data == f"mn:main:{fp}:"  # linked: back to root
    assert menu.text("set/lang") == "انتخاب زبان"
    with pytest.raises(KeyError):
        menu.markup("lang/set")                              # no such route
    with pytest.raises(KeyError):
        menu.action("set")                                   # a submenu is not an action


def test_menu_definition_errors():
    menu = Menu("m", "t")
    menu.button("a", "A")
    with pytest.raises(ValueError):
        menu.button("a", "again")
    with pytest.raises(ValueError):
        menu.button("bad id", "x")
    with pytest.raises(TypeError):
        menu.node("a").button("b", "B")                      # a button has no children
    with pytest.raises(ValueError):
        Menu("bad:name", "t")


def test_route_over_64_bytes_raises_clearly():
    menu = Menu("m", "t")
    node = menu.root
    for i in range(10):
        node = node.submenu(f"level_{i:02d}", f"L{i}")
    with pytest.raises(ValueError, match="64 bytes"):
        menu.markup(tuple(f"level_{i:02d}" for i in range(9)))


def _menu_dp(asynchronous=False):
    menu = _menu()
    dp = Dispatcher()
    dp.include_router(menu)
    if asynchronous:
        @dp.message(Command("menu"))
        async def open_menu(message):
            await menu.answer(message)

        @menu.on_action("fa", "en")
        async def pick(query, menu_action):
            await query.message.answer(f"زبان: {menu_action.id} از {'/'.join(menu_action.path)}")
    else:
        @dp.message(Command("menu"))
        def open_menu(message):
            menu.answer(message)

        @menu.on_action("fa", "en")
        def pick(query, menu_action):
            query.message.answer(f"زبان: {menu_action.id} از {'/'.join(menu_action.path)}")

        @dp.callback_query(menu.action("about"))            # anywhere, answering itself
        def about(query):
            query.answer("نسخهٔ ۱", show_alert=True)
    return dp, menu


def test_menu_navigation_back_stack_sync():
    dp, menu = _menu_dp()
    tester = BotTester(dp)
    assert tester.send_text("/menu").text == "منوی اصلی"
    nav = tester.press_button("⚙️ تنظیمات")
    assert nav.text == "تنظیمات" and nav.callback_answer.params.get("text") is None  # auto-answered
    assert tester.press_button("🌐 زبان").text == "انتخاب زبان"
    picked = tester.press_button("English")
    assert picked.text == "زبان: en از set/lang/en"
    assert len(picked.calls_of("answerCallbackQuery")) == 1    # the action was auto-answered once
    assert tester.press_button("« بازگشت").text == "تنظیمات"
    tester.press_button("🌐 زبان")
    assert tester.press_button("🏠").text == "منوی اصلی"
    # the linked submenu remembers it was opened from the root
    tester.press_button("🌐 Language")
    assert tester.press_button("« بازگشت").text == "منوی اصلی"
    about = tester.press_button("ℹ️ درباره ما")
    assert about.callback_answer.params["text"] == "نسخهٔ ۱"
    assert len(about.calls_of("answerCallbackQuery")) == 1


async def test_menu_navigation_async():
    dp, menu = _menu_dp(asynchronous=True)
    tester = AsyncBotTester(dp)
    await tester.send_text("/menu")
    await tester.press_button("🌐 Language")
    result = await tester.press_button("فارسی")
    assert result.text == "زبان: fa از lang/fa"
    assert len(result.calls_of("answerCallbackQuery")) == 1


def test_stale_menu_is_detected_and_rerendered():
    dp, menu = _menu_dp()
    tester = BotTester(dp)
    tester.send_text("/menu")
    old_fp = menu.fingerprint
    menu.button("new", "🆕 جدید")                          # the menu changed (e.g. a deploy)
    assert menu.fingerprint != old_fp
    result = tester.press_button("⚙️ تنظیمات")             # button of the old menu
    assert result.text == "منوی اصلی"                      # current root shown in place
    assert "قدیمی" in result.callback_answer.params["text"]
    assert ["🆕 جدید"] in [[b["text"]] for b in result.calls_of("editMessage")[0].inline_buttons()]
    # forged / removed routes are stale too
    forged = tester.send_callback(f"mn:main:{menu.fingerprint}:about/fa")
    assert forged.text == "منوی اصلی"
    assert not tester.send_callback("mn:other:abcd:x").handled


def test_lazy_texts_are_rendered_at_press_time():
    state = {"title": "اول"}
    menu = Menu("m", lambda: state["title"])
    menu.button("a", "A")
    assert menu.text() == "اول"
    state["title"] = "دوم"
    assert menu.text() == "دوم"
