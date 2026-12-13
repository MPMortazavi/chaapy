# --8<-- [start:imports]
import asyncio
import os

from chaapar import AsyncBot, Dispatcher, F, InlineKeyboardBuilder
from chaapar.filters import CallbackData, Command, CommandStart
from chaapar.fsm import FSMContext, State, StatesGroup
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
async def cancel(message, state: FSMContext):
    await state.clear()
    await message.answer("سفارش لغو شد. برای شروع دوباره /start را بفرستید.")


@dp.message(CommandStart(description="نمایش فروشگاه"))
async def start(message, state: FSMContext):
    await state.clear()
    await message.answer(catalog_title(0), reply_markup=catalog_markup(0))


@dp.callback_query(pages.filter())
async def turn_page(query, page: int):
    await query.message.edit_text(catalog_title(page), reply_markup=catalog_markup(page))
    await query.answer()
# --8<-- [end:catalog]


# --8<-- [start:product]
@dp.callback_query(ProductCb.filter(action="show"))
async def show_product(query, callback_data: ProductCb):
    product = PRODUCTS.get(callback_data.id)
    if product is None:
        await query.answer("این کالا دیگر موجود نیست.", show_alert=True)
        return
    kb = InlineKeyboardBuilder()
    kb.button(text="🛒 خرید", callback_data=ProductCb(id=callback_data.id, action="buy"))
    kb.button(text="« بازگشت به فهرست", callback_data=pages.callback(0))
    kb.adjust(1)
    await query.message.edit_text(
        f"{product['title']}\nقیمت: {product['price']:,} تومان", reply_markup=kb.as_markup()
    )
    await query.answer()
# --8<-- [end:product]


# --8<-- [start:checkout]
@dp.callback_query(ProductCb.filter(action="buy"))
async def buy(query, callback_data: ProductCb, state: FSMContext):
    await state.set_state(Checkout.quantity)
    await state.update_data(product_id=callback_data.id)
    await query.answer()
    await query.message.answer("چند عدد می‌خواهید؟ (عددی بین ۱ تا ۱۰)")


@dp.message(Checkout.quantity, F.text.func(str.isdigit))
async def got_quantity(message, state: FSMContext):
    quantity = int(message.text)  # int("۳") هم کار می‌کند
    if not 1 <= quantity <= 10:
        await message.answer("فقط بین ۱ تا ۱۰ عدد می‌شود سفارش داد.")
        return
    await state.update_data(quantity=quantity)
    await state.next()  # Checkout.phone
    await message.answer("شمارهٔ موبایلتان را بفرستید (مثلاً 09121234567).")


@dp.message(Checkout.quantity)
async def bad_quantity(message):
    await message.answer("لطفاً فقط یک عدد بفرستید، مثلاً 2.")


@dp.message(Checkout.phone, F.text.regexp(r"^(\+98|0)?9\d{9}$"))
async def got_phone(message, state: FSMContext):
    data = await state.update_data(phone=message.text)
    await state.next()  # Checkout.confirm
    product = PRODUCTS[data["product_id"]]
    total = product["price"] * data["quantity"]
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ تأیید", callback_data=ConfirmCb(yes=True))
    kb.button(text="❌ انصراف", callback_data=ConfirmCb(yes=False))
    await message.answer(
        f"{product['title']} × {data['quantity']}\nجمع: {total:,} تومان\nتلفن: {data['phone']}",
        reply_markup=kb.as_markup(),
    )


@dp.message(Checkout.phone)
async def bad_phone(message):
    await message.answer("این شماره معتبر نیست. دوباره امتحان کنید.")


@dp.callback_query(Checkout.confirm, ConfirmCb.filter())
async def confirm(query, callback_data: ConfirmCb, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    if callback_data.yes:
        text = f"✅ سفارش کالای {data['product_id']} ثبت شد. به‌زودی تماس می‌گیریم."
    else:
        text = "سفارش لغو شد."
    await query.message.edit_text(text)
    await query.answer()


@dp.callback_query()  # آخرین هندلر: هر دکمهٔ کهنه‌ای که هندلری نگرفت
async def stale_button(query):
    await query.answer("این دکمه دیگر فعال نیست.")
# --8<-- [end:checkout]


# --8<-- [start:main]
setup_auto_commands(dp)  # /start و /cancel با توضیحشان در فهرست دستورهای ربات


async def main() -> None:
    bot = AsyncBot(os.environ["CHAAPAR_TOKEN"])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
# --8<-- [end:main]
