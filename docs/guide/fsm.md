# FSM و ذخیره‌سازی

FSM (ماشین حالت متناهی) برای گفتگوهای چندمرحله‌ای است: فرم ثبت‌نام، فرایند خرید، نظرسنجی. ربات برای هر کاربر به خاطر می‌سپارد **در کدام مرحله** است (state) و **چه چیزهایی تا الان گفته** (data).

## نمونهٔ کامل: فرم ثبت‌نام

```mermaid
stateDiagram-v2
    direction LR
    [*] --> name: /form
    name --> age: اسم
    age --> age: ورودی غیرعددی
    age --> [*]: سن (پایان و clear)
    name --> [*]: /cancel
    age --> [*]: /cancel
```

=== "async"

    ```python
    from chaapar import Dispatcher, F
    from chaapar.filters import Command, StateFilter
    from chaapar.fsm import FSMContext, State, StatesGroup

    class Form(StatesGroup):          # (1)!
        name = State()
        age = State()

    dp = Dispatcher()

    @dp.message(Command("cancel"), StateFilter("*"))
    async def cancel(message, state: FSMContext):
        await state.clear()
        await message.answer("لغو شد.")

    @dp.message(Command("form"))
    async def start_form(message, state: FSMContext):
        await state.set_state(Form.name)                 # (2)!
        await message.answer("اسمت چیه؟")

    @dp.message(Form.name, F.text)                       # (3)!
    async def got_name(message, state: FSMContext):
        await state.update_data(name=message.text)       # (4)!
        await state.next()                               # (5)!
        await message.answer("چند سالته؟")

    @dp.message(Form.age, F.text.func(str.isdigit))
    async def got_age(message, state: FSMContext):
        data = await state.get_data()
        await state.clear()                              # (6)!
        await message.answer(f"خوشبختم {data['name']}، {message.text} ساله!")

    @dp.message(Form.age)
    async def bad_age(message):
        await message.answer("سن را با عدد بنویس، مثلاً 25.")
    ```

    1. هر `State` نام کاملی مثل `"Form:name"` می‌گیرد (نام کلاس + نام ویژگی).
    2. `set_state` وضعیت کاربر را عوض می‌کند. `None` یعنی بدون وضعیت.
    3. خود `State` یک فیلتر است: این هندلر فقط وقتی اجرا می‌شود که کاربر در `Form:name` باشد.
    4. `update_data` داده را **ادغام** می‌کند و dict کامل را برمی‌گرداند؛ `set_data` جایگزین می‌کند.
    5. `next()` به وضعیت بعدی همان گروه می‌رود (`Form:age`). `previous()` برعکس.
    6. `clear()` هم وضعیت و هم داده را پاک می‌کند.

=== "sync"

    ```python
    from chaapar import Dispatcher, F
    from chaapar.filters import Command, StateFilter
    from chaapar.fsm import State, StatesGroup, SyncFSMContext

    class Form(StatesGroup):          # (1)!
        name = State()
        age = State()

    dp = Dispatcher()

    @dp.message(Command("cancel"), StateFilter("*"))
    def cancel(message, state: SyncFSMContext):
        state.clear()
        message.answer("لغو شد.")

    @dp.message(Command("form"))
    def start_form(message, state: SyncFSMContext):
        state.set_state(Form.name)                 # (2)!
        message.answer("اسمت چیه؟")

    @dp.message(Form.name, F.text)                 # (3)!
    def got_name(message, state: SyncFSMContext):
        state.update_data(name=message.text)       # (4)!
        state.next()                               # (5)!
        message.answer("چند سالته؟")

    @dp.message(Form.age, F.text.func(str.isdigit))
    def got_age(message, state: SyncFSMContext):
        data = state.get_data()
        state.clear()                              # (6)!
        message.answer(f"خوشبختم {data['name']}، {message.text} ساله!")

    @dp.message(Form.age)
    def bad_age(message):
        message.answer("سن را با عدد بنویس، مثلاً 25.")
    ```

    1. هر `State` نام کاملی مثل `"Form:name"` می‌گیرد (نام کلاس + نام ویژگی).
    2. `set_state` وضعیت کاربر را عوض می‌کند. `None` یعنی بدون وضعیت.
    3. خود `State` یک فیلتر است: این هندلر فقط وقتی اجرا می‌شود که کاربر در `Form:name` باشد.
    4. `update_data` داده را **ادغام** می‌کند و dict کامل را برمی‌گرداند؛ `set_data` جایگزین می‌کند.
    5. `next()` به وضعیت بعدی همان گروه می‌رود (`Form:age`). `previous()` برعکس.
    6. `clear()` هم وضعیت و هم داده را پاک می‌کند.

با `AsyncBot` هندلرها `FSMContext` می‌گیرند (متدها `await` می‌شوند) و با `Bot` یک `SyncFSMContext` با همان متدها، بدون `await`.

## متدهای کانتکست

| متد | کار |
|---|---|
| `get_state()` | نام وضعیت فعلی (`"Form:name"`) یا `None` |
| `set_state(state=None)` | تنظیم وضعیت؛ `State`، رشته یا `None` |
| `get_data()` | کپی dict داده‌ها |
| `set_data(data)` | جایگزینی کامل داده‌ها |
| `update_data(data=None, **kwargs)` | ادغام و برگرداندن dict کامل |
| `get_value(key, default=None)` | یک مقدار از داده‌ها |
| `clear()` | پاک کردن وضعیت و داده |
| `next(group=None)` / `previous(group=None)` | رفتن به وضعیت بعدی/قبلی گروه؛ بعد از آخرین وضعیت (یا پیش از اولین) `None` می‌شود |

`raw_state` (رشتهٔ وضعیت فعلی) هم مستقیم به هندلرها تزریق می‌شود.

## فیلتر وضعیت

هر کدام از این‌ها را در `@dp.message(...)` یا `@dp.callback_query(...)` بگذارید:

```python
Form.name                           # دقیقاً همین وضعیت
Form                                # هر وضعیتی از گروه Form (و زیرگروه‌هایش)
StateFilter(Form.name, Form.age)    # یکی از این دو
StateFilter(None)                   # فقط بدون وضعیت
StateFilter("*")                    # همیشه
```

!!! danger "مهم‌ترین نکتهٔ FSM"
    هندلری که فیلتر وضعیت ندارد در **همهٔ** وضعیت‌ها اجرا می‌شود. اگر `@dp.message(F.text)` پیش از `@dp.message(Form.name)` ثبت شود، اسم کاربر را echo می‌کند و فرم هیچ‌وقت جلو نمی‌رود. دو راه حل:

    1. هندلرهای FSM را **زودتر** ثبت کنید (یا روترشان را زودتر include کنید).
    2. هندلرهای عمومی را به `StateFilter(None)` محدود کنید.

## گروه‌های تودرتو

```python
class Order(StatesGroup):
    product = State()

    class Delivery(StatesGroup):
        address = State()
        time = State()

Order.product.state             # "Order:product"
Order.Delivery.address.state    # "Order.Delivery:address"
Order.Delivery.address in Order # True
list(Order)                     # همهٔ وضعیت‌ها، زیرگروه‌ها هم
```

`@dp.message(Order)` همهٔ وضعیت‌های `Order` و `Order.Delivery` را می‌پذیرد. `next()` درون گروهی حرکت می‌کند که وضعیت فعلی را تعریف کرده؛ برای حرکت در فهرست کامل `Order` آن را صریح بدهید: `await state.next(Order)`.

## استراتژی کلید: وضعیت مال کیست؟

`Dispatcher(fsm_strategy=...)`:

| استراتژی | کلید | کاربرد |
|---|---|---|
| `"user_in_chat"` (پیش‌فرض) | کاربر در هر گفتگو | هر کاربر در هر گروه فرم جداگانه دارد |
| `"chat"` | کل گفتگو | وضعیت بین همهٔ اعضای گروه مشترک است (مثلاً بازی گروهی) |
| `"user"` | کاربر در همهٔ گفتگوها | فرمی که در گروه شروع و در خصوصی ادامه پیدا می‌کند |

شناسهٔ ربات هم همیشه بخشی از کلید است، پس چند ربات با یک storage تداخلی ندارند.

## ذخیره‌سازی‌ها

### `MemoryStorage` (پیش‌فرض)

در حافظه و thread-safe؛ با ری‌استارت ربات پاک می‌شود. برای توسعه و ربات‌های کوچک.

### `JSONFileStorage`

```python
from chaapar.fsm import JSONFileStorage

dp = Dispatcher(storage=JSONFileStorage("fsm.json"))
```

- هر تغییر **اتمیک** روی دیسک نوشته می‌شود (فایل موقت + `os.replace`)، پس فایل هیچ‌وقت نیمه‌نوشته نمی‌ماند.
- داده باید JSON-پذیر باشد. مقدار غیرقابل‌تبدیل (مثلاً `datetime`) همان موقع در `set_data`/`update_data` خطا می‌دهد، نه بعداً.
- داده‌ای که در حافظه می‌ماند همان چیزی است که بعد از ری‌استارت خوانده می‌شود؛ مثلاً کلید عددی dict به رشته تبدیل می‌شود.
- مناسب ربات‌های کوچک با یک پروسه؛ برای چند پروسه یا ترافیک زیاد Redis بهتر است.

### Redis {#redis}

```bash
pip install "chaapy[redis]"
```

```python
from chaapar import Dispatcher
from chaapar.fsm import RedisStorage

dp = Dispatcher(storage=RedisStorage.from_url("redis://localhost:6379/0", state_ttl=86400))
```

| پارامتر | توضیح |
|---|---|
| `redis` / `aredis` / `url` | کلاینت sync، کلاینت async (`redis.asyncio`) یا آدرس |
| `prefix` | پیشوند کلیدها (پیش‌فرض `"fsm"`): `fsm:<bot>:<chat>:<user>:state` |
| `state_ttl` / `data_ttl` | ثانیه تا انقضای وضعیت/داده‌ای که دست نخورده (`None` = هرگز) |
| `json_dumps` / `json_loads` | سریال‌ساز دلخواه داده |
| `connection_kwargs` | تنظیمات اضافهٔ اتصال |

هم با `Bot` و هم `AsyncBot` کار می‌کند (با `AsyncBot` از `redis.asyncio` استفاده می‌شود و event loop قفل نمی‌شود). کتابخانهٔ `redis` فقط وقتی ایمپورت می‌شود که از این storage استفاده کنید.

!!! tip "TTL برای فرم‌های رهاشده"
    کاربرانی که فرم را نیمه‌کاره رها می‌کنند وضعیتشان برای همیشه می‌ماند. با `state_ttl=86400` وضعیت‌های رهاشده بعد از یک روز خودکار پاک می‌شوند.

### storage دلخواه

از `BaseStorage` ارث ببرید و چهار متد sync را بنویسید؛ نسخه‌های async به‌طور پیش‌فرض همان‌ها را صدا می‌زنند:

```python
from chaapar.fsm import BaseStorage, StorageKey

class SqliteStorage(BaseStorage):
    def get_state(self, key: StorageKey): ...
    def set_state(self, key: StorageKey, state): ...       # state=None یعنی حذف
    def get_data(self, key: StorageKey) -> dict: ...
    def set_data(self, key: StorageKey, data: dict): ...   # dict خالی یعنی حذف
    def close(self): ...
```

اگر درایور async دارید (مثلاً asyncpg)، به‌جایش `aget_state`، `aset_state`، `aget_data`، `aset_data` و `aclose` را override کنید. `StorageKey` سه فیلد `bot_id`، `chat_id` و `user_id` دارد و `str(key)` آن‌ها را با `:` به هم وصل می‌کند.

## FSM و هم‌زمانی

اگر کاربر دو پیام پشت سر هم بفرستد، ممکن است نگران باشید هر دو وضعیت قدیمی را بخوانند. chaapy آپدیت‌های **یک گفتگو** را همیشه به ترتیب و یکی‌یکی پردازش می‌کند، پس پیام دوم وضعیت را بعد از تمام شدن هندلر اول می‌بیند. جزئیات در [ترتیب و هم‌زمانی](concurrency.md).

## تست FSM

```python
from chaapar.testing import BotTester

tester = BotTester(dp)                     # dp: نسخهٔ sync بالا
tester.send_text("/form")
assert tester.get_state() == "Form:name"
tester.send_text("پارسا")
assert tester.get_data() == {"name": "پارسا"}
assert tester.send_text("بیست").text == "سن را با عدد بنویس، مثلاً 25."
assert tester.send_text("25").text == "خوشبختم پارسا، 25 ساله!"
assert tester.get_state() is None
```

## اشتباه‌های رایج

??? failure "تغییر dict برگشتی ذخیره نمی‌شود"
    `get_data()` یک **کپی** برمی‌گرداند. `data = await state.get_data(); data["x"] = 1` چیزی را ذخیره نمی‌کند؛ از `update_data(x=1)` استفاده کنید.

??? failure "`state` برابر `None` است"
    وقتی آپدیت نه گفتگو دارد نه فرستنده، کانتکستی ساخته نمی‌شود. در عمل برای پیام و کلیک همیشه هست.

??? failure "زبان کاربر بعد از `clear()` پاک شد؟"
    نه؛ [`i18n`](../tools/i18n.md) زبان را در رکوردی جدا نگه می‌دارد که `state.clear()` به آن دست نمی‌زند.

??? failure "`next()` به `None` رسید"
    `next()` در آخرین وضعیت گروه، وضعیت را `None` می‌کند (پایان فرم). اگر وضعیت فعلی در هیچ گروهی نباشد، `next()` به اولین وضعیت گروهی که صریحاً داده‌اید می‌رود.
