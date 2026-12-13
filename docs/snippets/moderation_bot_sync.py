# --8<-- [start:imports]
import os
from datetime import timedelta

from chaapar import Bot, Dispatcher, ThrottlingMiddleware
from chaapar.exceptions import Forbidden
from chaapar.filters import Command, ExceptionTypeFilter, FromUser, HasLink, IsGroup
from chaapar.fsm import SyncFSMContext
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
def anti_link(message, links: list, state: SyncFSMContext):
    message.delete()
    warnings = (state.get_value("warnings", 0)) + 1
    user = message.from_user
    if warnings >= MAX_WARNINGS:
        state.update_data(warnings=0)
        message.chat.mute(user.id, until=timedelta(hours=1))
        message.answer(f"🔇 {user.mention} به خاطر ارسال لینک برای یک ساعت ساکت شد.")
    else:
        state.update_data(warnings=warnings)
        message.answer(
            f"⚠️ {user.mention} ارسال لینک ممنوع است. (اخطار {_fa(warnings)} از {_fa(MAX_WARNINGS)})"
        )


def _fa(number: int) -> str:
    """عدد با رقم‌های فارسی."""
    return str(number).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
# --8<-- [end:antilink]


# --8<-- [start:admin]
@dp.message(IsGroup(), Command("ban"), FromUser(ADMINS))
def ban(message, command):
    if not command.args or not command.args.isdigit():
        message.reply("استفاده: /ban <آیدی عددی کاربر>")
        return
    message.chat.ban(int(command.args))
    message.reply(f"⛔️ کاربر {command.args} از گروه اخراج شد.")


@dp.message(IsGroup(), Command("mute"), FromUser(ADMINS))
def mute(message, command):
    args = command.args_list                     # "/mute 77 30" -> ["77", "30"]
    if not args or not args[0].isdigit():
        message.reply("استفاده: /mute <آیدی> [دقیقه]")
        return
    minutes = int(args[1]) if len(args) > 1 and args[1].isdigit() else 60
    message.chat.mute(int(args[0]), until=timedelta(minutes=minutes))
    message.reply(f"🔇 کاربر {args[0]} برای {_fa(minutes)} دقیقه ساکت شد.")


@dp.message(IsGroup(), Command("rules"))
def rules(message):
    message.answer("📜 قوانین: لینک نفرستید، به هم احترام بگذارید.")


@dp.errors(ExceptionTypeFilter(Forbidden))
def no_rights(event, exception, bot):
    chat = event.update.chat
    if chat is not None:
        bot.send_message(chat.id, "ربات دسترسی مدیریتی لازم را ندارد. لطفاً آن را مدیر کنید.")
# --8<-- [end:admin]


# --8<-- [start:main]
if __name__ == "__main__":
    dp.run_polling(Bot(os.environ["CHAAPAR_TOKEN"]), workers=4)
# --8<-- [end:main]
