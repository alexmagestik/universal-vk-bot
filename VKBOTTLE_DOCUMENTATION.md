# Документация по библиотеке VKBottle

VKBottle — асинхронный фреймворк для создания ботов ВКонтакте на Python.

---

## Содержание

1. [Установка](#установка)
2. [Быстрый старт](#быстрый-старт)
3. [API запросы](#api-запросы)
4. [Создание бота](#создание-бота)
5. [Правила (Rules)](#правила-rules)
6. [Разделение кода](#разделение-кода)
7. [Клавиатуры](#клавиатуры)
8. [Вложения](#вложения)
9. [Шаблоны (Templates)](#шаблоны-templates)
10. [Обработка ошибок](#обработка-ошибок)
11. [CallbackAPI](#callbackapi)
12. [Мидлвари](#мидлвари)
13. [State Dispenser](#state-dispenser)

---

## Установка

```bash
pip install vkbottle
```

---

## Быстрый старт

### Импорт API

```python
from vkbottle import API
```

### Первый запрос

```python
import asyncio
from vkbottle import API

async def main():
    api = API("ваш_токен")
    await api.wall.post(message="#vkbottle прекрасен!")

asyncio.run(main())
```

---

## API запросы

`API` — инструмент для запросов к API ВКонтакте с полной типизацией.

### Инициализация

```python
from vkbottle import API

api = API("ваш_токен")
# или с использованием нескольких токенов (token generator)
api = API(["токен1", "токен2"])
```

### Примеры запросов

```python
# Получение информации о пользователях
users = await api.users.get(user_ids=1)

# Отправка сообщения
await api.messages.send(peer_id=123, message="Привет!", random_id=0)

# Пост на стене
await api.wall.post(message="Текст поста")
```

---

## Создание бота

### Базовый бот

```python
from vkbottle.bot import Bot, Message

bot = Bot(token="ваш_токен")

@bot.on.message(text="Привет")
async def hi_handler(message: Message):
    users_info = await bot.api.users.get(message.from_id)
    await message.answer(f"Привет, {users_info[0].first_name}!")

bot.run_forever()
```

### Типы декораторов для сообщений

| Декоратор | Описание |
|-----------|----------|
| `@bot.on.message()` | Обрабатывает сообщения из бесед и личных переписок |
| `@bot.on.private_message()` | Обрабатывает сообщения только из личных переписок |
| `@bot.on.chat_message()` | Обрабатывает сообщения только из бесед |

### Инициализация бота

```python
# Токеном
bot = Bot(token="token")

# С объектом API
bot = Bot(api=api)
```

### Запуск бота

```python
# Из синхронной среды
bot.run_forever()

# Из асинхронной среды
await bot.run_polling()
```

---

## Правила (Rules)

Правила определяют, какие сообщения будут обрабатываться хендлерами.

### Встроенные правила

```python
from vkbottle.dispatch.rules.base import CommandRule

# Использование напрямую
@bot.on.message(CommandRule("say", ["!", "/"], 1))
async def say_handler(message: Message, args: tuple[str]):
    await message.answer(f"<<{args[0]}>>")

# Использование шортката
@bot.on.message(command=("say", 1))
async def say_handler(message: Message, args: tuple[str]):
    await message.answer(f"<<{args[0]}>>")
```

### Создание собственного правила

```python
from typing import Any, Union
from vkbottle.bot import Message
from vkbottle.dispatch.rules import ABCRule

class MyRule(ABCRule[Message]):
    def __init__(self, lt: int = 100):
        self.lt = lt

    async def check(self, event: Message) -> Union[dict[str, Any], bool]:
        return len(event.text) < self.lt

# Регистрация правила
bot.labeler.custom_rules["my_rule"] = MyRule

# Использование
@bot.on.message(my_rule=50)
async def short_message_handler(message: Message):
    await message.answer("Короткое сообщение!")
```

### Правила-врапперы

```python
# FuncRule - принимает функцию
@bot.on.message(func=lambda message: len(message.text) < 100)
async def short_handler(message: Message):
    await message.answer("Короткое сообщение!")
```

---

## Разделение кода

### Структура файлов

```
/src/
├── handlers/
│   ├── __init__.py
│   ├── admin.py
│   ├── chat.py
│   └── ping.py
├── bot.py
└── config.py
```

### config.py

```python
from vkbottle import API, BuiltinStateDispenser
from vkbottle.bot import BotLabeler

api = API("token")
labeler = BotLabeler()
state_dispenser = BuiltinStateDispenser()
```

### handlers/ping.py

```python
from config import labeler

@labeler.message(text="ping")
async def ping_handler(message):
    await message.answer("pong")
```

### handlers/__init__.py

```python
from .chat import chat_labeler
from .admin import admin_labeler
from .ping import labeler

__all__ = ("admin_labeler", "chat_labeler", "labeler")
```

### bot.py

```python
from vkbottle import Bot
from config import api, state_dispenser, labeler
from handlers import chat_labeler, admin_labeler

labeler.load(chat_labeler)
labeler.load(admin_labeler)

bot = Bot(
    api=api,
    labeler=labeler,
    state_dispenser=state_dispenser,
)

bot.run_forever()
```

### Auto Rules

```python
from vkbottle.bot import BotLabeler, Message, rules

chat_labeler = BotLabeler()
chat_labeler.auto_rules = [
    rules.PeerRule(from_chat=True),
    # другие правила
]
```

---

## Клавиатуры

### Создание клавиатуры

```python
from vkbottle import Keyboard, KeyboardButtonColor, Text

keyboard = Keyboard(one_time=False, inline=False)
keyboard.add(Text("Кнопка 1"), color=KeyboardButtonColor.PRIMARY)
keyboard.add(Text("Кнопка 2"), color=KeyboardButtonColor.SECONDARY)
keyboard.row()
keyboard.add(Text("Кнопка 3"), color=KeyboardButtonColor.POSITIVE)

# Отправка клавиатуры
@bot.on.message()
async def send_keyboard(message: Message):
    await message.answer("Ваша клавиатура:", keyboard=keyboard.get_json())
```

### Методы Keyboard

| Метод | Описание |
|-------|----------|
| `add(action, color)` | Добавляет кнопку к текущему ряду |
| `row()` | Создаёт следующий ряд кнопок |
| `get_json()` | Преобразует клавиатуру в JSON |

---

## Вложения

### Отправка существующего вложения

```python
attachment = "photo-41629685_457239401"

@bot.on.message()
async def send_attachment(message: Message):
    await message.answer("Смотри вложение!", attachment=attachment)
```

### Загрузка и отправка вложения

```python
from vkbottle import BotUploader

uploader = BotUploader(bot.api)

@bot.on.message()
async def upload_and_send(message: Message):
    attachment = await uploader.photo("/path/to/photo.jpg", peer_id=message.peer_id)
    await message.answer("Вот фото!", attachment=attachment)
```

---

## Шаблоны (Templates)

### Создание шаблона карусели

```python
from vkbottle.tools import template_gen, TemplateElement

my_template = template_gen(
    TemplateElement(
        title="Заголовок",
        description="Описание",
        photo_id="photo-41629685_457239401",
        buttons=[...]
    ),
    TemplateElement(...)
)

# Отправка шаблона
@bot.on.message()
async def send_template(message: Message):
    await message.answer("Отправляю шаблон...", template=my_template)
```

---

## Обработка ошибок

### VKAPIError

```python
from vkbottle import VKAPIError

try:
    await api.wall.post()
except VKAPIError as e:
    print(f"Ошибка {e.code}: {e.error_msg}")
```

### Обработка конкретных ошибок

```python
try:
    await api.messages.send(peer_id=1, message="Привет!", random_id=0)
except VKAPIError[902] as e:
    print("Не могу отправить из-за настроек приватности")
except VKAPIError as e:
    print(f"Не могу отправить: {e.error_msg}")
```

### ErrorHandler

```python
from vkbottle import Bot, VKAPIError

bot = Bot("token")

@bot.error_handler.register_error_handler(RuntimeError)
async def runtime_error_handler(e: RuntimeError):
    print(f"Ошибка runtime: {e}")

@bot.error_handler.register_error_handler(VKAPIError[902])
async def unable_to_write_handler(e: VKAPIError):
    print(f"Человек не разрешил писать: {e}")

# Регистрация для нескольких типов ошибок
@bot.error_handler.register_error_handler(TypeError, ValueError)
async def type_or_value_error_handler(e: TypeError | ValueError):
    print(f"Ошибка type или value: {e}")

@bot.error_handler.register_error_handler(*VKAPIError[6, 9])
async def limit_reached_handler(e: VKAPIError):
    print(f"Слишком много запросов: {e}")
```

---

## CallbackAPI

### Настройка

```python
import os
from vkbottle.callback import BotCallback
from vkbottle import Bot

TOKEN = os.getenv("VK_TOKEN")
url = "http://example.com/webhook"
title = "server"

callback = BotCallback(url=url, title=title)
bot = Bot(token=TOKEN, callback=callback)

# Обработка событий
await bot.process_event(event)
```

### Пример с aiohttp

```python
from aiohttp import web
from vkbottle import Bot
from vkbottle.callback import BotCallback

TOKEN = "your_token"
url = "http://example.com/webhook"
title = "server"

callback = BotCallback(url=url, title=title)
bot = Bot(token=TOKEN, callback=callback)

app = web.Application()

async def handle(request):
    data = await request.json()
    await bot.process_event(data)
    return web.Response(text="ok")

app.router.add_post("/webhook", handle)
web.run_app(app, port=8080)
```

---

## Мидлвари

### Создание мидлвари

```python
from vkbottle import BaseMiddleware

class MyMiddleware(BaseMiddleware):
    async def pre(self, message):
        # Код до обработки хендлера
        print(f"Получено сообщение: {message.text}")

    async def post(self, message, view, exception=None):
        # Код после обработки хендлера
        pass

# Подключение мидлвари
bot.labeler.message_middleware.append(MyMiddleware())
```

---

## State Dispenser

### Использование состояний

```python
from vkbottle import BuiltinStateDispenser, State

# Определение состояний
START = State("start")
NAME = State("name")

state_dispenser = BuiltinStateDispenser()

@bot.on.message(text="начать")
async def start_handler(message: Message):
    await state_dispenser.set(message.peer_id, START)
    await message.answer("Как вас зовут?")

@bot.on.message(state=NAME)
async def name_handler(message: Message):
    name = message.text
    await state_dispenser.delete(message.peer_id)
    await message.answer(f"Привет, {name}!")
```

---

## Полезные ссылки

- [Документация VKBottle](https://vkbottle.readthedocs.io/ru/latest/)
- [GitHub VKBottle](https://github.com/vkbottle/vkbottle)
- [API ВКонтакте](https://dev.vk.com/)
- [Список ошибок API](https://dev.vk.com/reference/errors)

---

## Рекомендуемые IDE

- **PyCharm** — лучшая поддержка type hints
- **VS Code** + расширение Python — хорошая альтернатива

---

## FAQ

**Q: Как получить токен сообщества?**
A: Создайте приложение на [dev.vk.com](https://dev.vk.com/), перейдите в настройки сообщества и скопируйте "Ключ доступа сообщества".

**Q: Как включить лонгпол?**
A: В настройках сообщества → API → Long Poll → версия 5.131 → выберите нужные события.

**Q: Юзербот или бот сообщества?**
A: Класс `Bot` предназначен для ботов сообществ. Для юзерботов используйте класс `User` из `vkbottle.user`.
