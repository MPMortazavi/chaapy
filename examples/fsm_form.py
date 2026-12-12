"""Registration form with FSM (async)."""
import os

from chaapar import AsyncBot, Dispatcher, F, ReplyKeyboardBuilder
from chaapar.filters import Command, StateFilter
from chaapar.fsm import FSMContext, State, StatesGroup, any_state
from chaapar.types import Message
from chaapar.utils import remove_keyboard

dp = Dispatcher()


class Register(StatesGroup):
    name = State()
    age = State()
    city = State()


@dp.message(Command("register"))
async def register(message: Message, state: FSMContext) -> None:
    await state.set_state(Register.name)
    await message.answer("اسمت چیه؟ (/cancel برای لغو)")


@dp.message(Command("cancel"), StateFilter(any_state))
async def cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("لغو شد.", reply_markup=remove_keyboard())


@dp.message(Register.name, F.text)
async def got_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=message.text)
    await state.set_state(Register.age)
    await message.answer("چند سالته؟")


@dp.message(Register.age, F.text.func(str.isdigit))
async def got_age(message: Message, state: FSMContext) -> None:
    await state.update_data(age=int(message.text))
    await state.set_state(Register.city)
    kb = ReplyKeyboardBuilder()
    for city in ("تهران", "مشهد", "اصفهان", "شیراز"):
        kb.button(text=city)
    kb.adjust(2)
    await message.answer("کدوم شهر؟", reply_markup=kb.as_markup(one_time_keyboard=True))


@dp.message(Register.age)
async def bad_age(message: Message) -> None:
    await message.answer("لطفاً فقط عدد بفرست.")


@dp.message(Register.city, F.text)
async def got_city(message: Message, state: FSMContext) -> None:
    data = await state.update_data(city=message.text)
    await state.clear()
    await message.answer(f"ثبت شد ✅\n{data['name']}، {data['age']} ساله از {data['city']}",
                         reply_markup=remove_keyboard())


if __name__ == "__main__":
    dp.run_polling(AsyncBot(os.environ["CHAAPAR_TOKEN"]))
