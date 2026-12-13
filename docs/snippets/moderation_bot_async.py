# --8<-- [start:imports]
import asyncio
import os
from datetime import timedelta

from chaapar import AsyncBot, Dispatcher, ThrottlingMiddleware
from chaapar.exceptions import Forbidden
from chaapar.filters import Command, ExceptionTypeFilter, FromUser, HasLink, IsGroup
from chaapar.fsm import FSMContext
from chaapar.utils import ErrorReporter
# --8<-- [end:imports]

# --8<-- [start:setup]
ADMINS = [111, 222]          # آیدی عددی مدیرهای گروه
MAX_WARNINGS = 3

dp = Dispatcher()            # fsm_strategy پیش‌فرض: هر کاربر در هر گروه وضعیت جدا دارد

# ضداسپم: هر کاربر حداکثر ۳ پیام در ۱۰ ثانیه؛ مدیرها معاف‌اند
dp.message.middleware(ThrottlingMiddleware(limit=3, period=10, exempt=ADMINS))

# خطاهای پیش‌بینی‌نشده برای مدیرها فرستاده می‌شوند (Forbidden را خودمان مدیریت می‌کنیم)
ErrorReporter(admin_ids=ADMINS, ignore=[Forbidden]).setup(dp)
# --8<-- [end:setup]


# --8<-- [start:antilink]
@dp.message(IsGroup(), HasLink(), ~FromUser(ADMINS), flags={"throttling": False})
async def anti_link(message, links: list, state: FSMContext):
    await message.delete()
    warnings = (await state.get_value("warnings", 0)) + 1
    user = message.from_user
    if warnings >= MAX_WARNINGS:
        await state.update_data(warnings=0)
        await message.chat.mute(user.id, until=timedelta(hours=1))
        await message.answer(f"🔇 {user.mention} به خاطر ارسال لینک برای یک ساعت ساکت شد.")
    else:
        await state.update_data(warnings=warnings)
        await message.answer(
            f"⚠️ {user.mention} ارسال لینک ممنوع است. (اخطار {_fa(warnings)} از {_fa(MAX_WARNINGS)})"
        )


def _fa(number: int) -> str:
    """عدد با رقم‌های فارسی."""
    return str(number).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
# --8<-- [end:antilink]


# --8<-- [start:admin]
@dp.message(IsGroup(), Command("ban"), FromUser(ADMINS))
async def ban(message, command):
    if not command.args or not command.args.isdigit():
        await message.reply("استفاده: /ban <آیدی عددی کاربر>")
        return
    await message.chat.ban(int(command.args))
    await message.reply(f"⛔️ کاربر {command.args} از گروه اخراج شد.")


@dp.message(IsGroup(), Command("mute"), FromUser(ADMINS))
async def mute(message, command):
    args = command.args_list                     # "/mute 77 30" -> ["77", "30"]
    if not args or not args[0].isdigit():
        await message.reply("استفاده: /mute <آیدی> [دقیقه]")
        return
    minutes = int(args[1]) if len(args) > 1 and args[1].isdigit() else 60
    await message.chat.mute(int(args[0]), until=timedelta(minutes=minutes))
    await message.reply(f"🔇 کاربر {args[0]} برای {_fa(minutes)} دقیقه ساکت شد.")


@dp.message(IsGroup(), Command("rules"))
async def rules(message):
    await message.answer("📜 قوانین: لینک نفرستید، به هم احترام بگذارید.")


@dp.errors(ExceptionTypeFilter(Forbidden))
async def no_rights(event, exception, bot):
    chat = event.update.chat
    if chat is not None:
        await bot.send_message(chat.id, "ربات دسترسی مدیریتی لازم را ندارد. لطفاً آن را مدیر کنید.")
# --8<-- [end:admin]


# --8<-- [start:main]
async def main() -> None:
    bot = AsyncBot(os.environ["CHAAPAR_TOKEN"])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
# --8<-- [end:main]
