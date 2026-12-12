"""Inline buttons + typed CallbackData + routers + middleware + error handler."""
import logging
import os

from chaapar import AsyncBot, BaseMiddleware, Dispatcher, F, InlineKeyboardBuilder, Router
from chaapar.exceptions import Forbidden
from chaapar.filters import CallbackData, Command, ExceptionTypeFilter
from chaapar.types import CallbackQuery, Message

PRODUCTS = {1: ("کتاب", 120_000), 2: ("ماگ", 85_000), 3: ("تی‌شرت", 240_000)}


class ProductCB(CallbackData, prefix="prod"):
    id: int
    action: str


class LogMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        logging.info("update from %s", data["event_from_user"].id if data["event_from_user"] else "?")
        return await handler(event, data)


shop = Router(name="shop")


@shop.message(Command("shop"))
async def show_shop(message: Message) -> None:
    kb = InlineKeyboardBuilder()
    for pid, (name, price) in PRODUCTS.items():
        kb.button(text=f"{name} – {price:,} تومان", callback_data=ProductCB(id=pid, action="view"))
    kb.button(text="سایت ما", url="https://example.com")
    kb.adjust(1)
    await message.answer("محصولات:", reply_markup=kb.as_markup())


@shop.callback_query(ProductCB.filter(action="view"))
async def view(query: CallbackQuery, callback_data: ProductCB) -> None:
    name, price = PRODUCTS[callback_data.id]
    kb = InlineKeyboardBuilder()
    kb.button(text="🛒 خرید", callback_data=ProductCB(id=callback_data.id, action="buy"))
    kb.button(text="کد تخفیف", copy="CHAAPAR-20")
    await query.answer()
    await query.message.edit_text(f"{name}\nقیمت: {price:,} تومان", reply_markup=kb.as_markup())


@shop.callback_query(ProductCB.filter(action="buy"))
async def buy(query: CallbackQuery, callback_data: ProductCB) -> None:
    await query.answer("به سبد اضافه شد ✅", show_alert=True)


dp = Dispatcher()
dp.update.outer_middleware(LogMiddleware())
dp.include_router(shop)


@dp.errors(ExceptionTypeFilter(Forbidden))
async def on_forbidden(event, exception: Forbidden) -> None:
    logging.warning("No access: %s", exception.description)


@dp.startup()
async def on_startup(bot: AsyncBot) -> None:
    await bot.set_my_commands([("shop", "نمایش محصولات"), ("start", "شروع ربات")])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    dp.run_polling(AsyncBot(os.environ["CHAAPAR_TOKEN"]), skip_updates=True)
