# --8<-- [start:imports]
import os

from chaapar import Bot, Dispatcher, F, InlineKeyboardBuilder
from chaapar.filters import CallbackData, Command, CommandStart
from chaapar.fsm import State, StatesGroup, SyncFSMContext
from chaapar.utils import Pagination, setup_auto_commands
# --8<-- [end:imports]

# --8<-- [start:data]
PRODUCTS = {i: {"title": f"کالای {i}", "price": 25_000 * i} for i in range(1, 13)}


class ProductCb(CallbackData, prefix="p"):
    id: int
    action: str  # "show" یا "buy"


class ConfirmCb(CallbackData, prefix="ok"):
    yes: bool


class Checkout(StatesGroup):
    quantity = State()
    phone = State()
    confirm = State()
# --8<-- [end:data]


# --8<-- [start:catalog]
dp = Dispatcher()
pages = Pagination("shop", per_page=5, columns=1)


def catalog_markup(page: int):
    return pages.keyboard(
        list(PRODUCTS),
        page,
        button=lambda pid: (PRODUCTS[pid]["title"], ProductCb(id=pid, action="show")),
    ).as_markup()


def catalog_title(page: int) -> str:
    return f"🛍 فروشگاه — صفحهٔ {pages.clamp(page, len(PRODUCTS)) + 1}"


@dp.message(Command("cancel", description="لغو سفارش در حال انجام"))
def cancel(message, state: SyncFSMContext):
    state.clear()
    message.answer("سفارش لغو شد. برای شروع دوباره /start را بفرستید.")


@dp.message(CommandStart(description="نمایش فروشگاه"))
def start(message, state: SyncFSMContext):
    state.clear()
    message.answer(catalog_title(0), reply_markup=catalog_markup(0))


@dp.callback_query(pages.filter())
def turn_page(query, page: int):
    query.message.edit_text(catalog_title(page), reply_markup=catalog_markup(page))
    query.answer()
# --8<-- [end:catalog]


# --8<-- [start:product]
@dp.callback_query(ProductCb.filter(action="show"))
def show_product(query, callback_data: ProductCb):
    product = PRODUCTS.get(callback_data.id)
    if product is None:
        query.answer("این کالا دیگر موجود نیست.", show_alert=True)
        return
    kb = InlineKeyboardBuilder()
    kb.button(text="🛒 خرید", callback_data=ProductCb(id=callback_data.id, action="buy"))
    kb.button(text="« بازگشت به فهرست", callback_data=pages.callback(0))
    kb.adjust(1)
    query.message.edit_text(
        f"{product['title']}\nقیمت: {product['price']:,} تومان", reply_markup=kb.as_markup()
    )
    query.answer()
# --8<-- [end:product]


# --8<-- [start:checkout]
@dp.callback_query(ProductCb.filter(action="buy"))
def buy(query, callback_data: ProductCb, state: SyncFSMContext):
    state.set_state(Checkout.quantity)
    state.update_data(product_id=callback_data.id)
    query.answer()
    query.message.answer("چند عدد می‌خواهید؟ (عددی بین ۱ تا ۱۰)")


@dp.message(Checkout.quantity, F.text.func(str.isdigit))
def got_quantity(message, state: SyncFSMContext):
    quantity = int(message.text)  # int("۳") هم کار می‌کند
    if not 1 <= quantity <= 10:
        message.answer("فقط بین ۱ تا ۱۰ عدد می‌شود سفارش داد.")
        return
    state.update_data(quantity=quantity)
    state.next()  # Checkout.phone
    message.answer("شمارهٔ موبایلتان را بفرستید (مثلاً 09121234567).")


@dp.message(Checkout.quantity)
def bad_quantity(message):
    message.answer("لطفاً فقط یک عدد بفرستید، مثلاً 2.")


@dp.message(Checkout.phone, F.text.regexp(r"^(\+98|0)?9\d{9}$"))
def got_phone(message, state: SyncFSMContext):
    data = state.update_data(phone=message.text)
    state.next()  # Checkout.confirm
    product = PRODUCTS[data["product_id"]]
    total = product["price"] * data["quantity"]
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ تأیید", callback_data=ConfirmCb(yes=True))
    kb.button(text="❌ انصراف", callback_data=ConfirmCb(yes=False))
    message.answer(
        f"{product['title']} × {data['quantity']}\nجمع: {total:,} تومان\nتلفن: {data['phone']}",
        reply_markup=kb.as_markup(),
    )


@dp.message(Checkout.phone)
def bad_phone(message):
    message.answer("این شماره معتبر نیست. دوباره امتحان کنید.")


@dp.callback_query(Checkout.confirm, ConfirmCb.filter())
def confirm(query, callback_data: ConfirmCb, state: SyncFSMContext):
    data = state.get_data()
    state.clear()
    if callback_data.yes:
        text = f"✅ سفارش کالای {data['product_id']} ثبت شد. به‌زودی تماس می‌گیریم."
    else:
        text = "سفارش لغو شد."
    query.message.edit_text(text)
    query.answer()


@dp.callback_query()  # آخرین هندلر: هر دکمهٔ کهنه‌ای که هندلری نگرفت
def stale_button(query):
    query.answer("این دکمه دیگر فعال نیست.")
# --8<-- [end:checkout]


# --8<-- [start:main]
setup_auto_commands(dp)  # /start و /cancel با توضیحشان در فهرست دستورهای ربات


if __name__ == "__main__":
    dp.run_polling(Bot(os.environ["CHAAPAR_TOKEN"]), workers=4)
# --8<-- [end:main]
