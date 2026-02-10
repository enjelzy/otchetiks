import asyncio
import os
import logging
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, InputMediaPhoto
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from config import BOT_TOKEN
try:
    # Опционально: ID чата руководителя можно задать в config.py как MANAGER_CHAT_ID
    from config import MANAGER_CHAT_ID as _MANAGER_CHAT_ID  # type: ignore
except Exception:
    _MANAGER_CHAT_ID = None


# Класс для callback данных кнопок
class MenuCallback(CallbackData, prefix="menu"):
    action: str
    sub_action: str = None


# Состояния для FSM
class ReportStates(StatesGroup):
    waiting_for_name = State()
    waiting_for_location = State()
    waiting_for_date = State()
    waiting_for_result = State()
    waiting_for_participants = State()
    waiting_for_description = State()
    waiting_for_link = State()
    waiting_for_photo = State()

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Инициализация бота и диспетчера
storage = MemoryStorage()
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=storage)
MANAGER_CHAT_ID = None
try:
    if _MANAGER_CHAT_ID is not None:
        MANAGER_CHAT_ID = int(_MANAGER_CHAT_ID)  # type: ignore
except Exception:
    MANAGER_CHAT_ID = None
if MANAGER_CHAT_ID is None:
    # Альтернатива: можно задать через переменную окружения MANAGER_CHAT_ID
    env_manager = os.getenv("MANAGER_CHAT_ID")
    if env_manager:
        try:
            MANAGER_CHAT_ID = int(env_manager)
        except Exception:
            MANAGER_CHAT_ID = None

SKIP_LINK_MARKUP = InlineKeyboardMarkup(
    inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Пропустить",
                callback_data=MenuCallback(action="skip_link").pack()
            )
        ]
    ]
)

async def finalize_report(message: Message, state: FSMContext):
    """
    Формирует и отправляет итоговый отчет
    """
    data = await state.get_data()

    photos = data.get('photos', []) or []
    photo_count = len(photos)

    user_info = f"{message.from_user.first_name} {message.from_user.last_name or ''} (@{message.from_user.username or 'без username'})"

    event_type = data.get('type', data.get('event_type_display', 'Не указано'))
    category = data.get('category', 'Не указано')
    sub_category = data.get('sub_category', '')

    if sub_category:
        category_full = f"{event_type} → {category} → {sub_category}"
    elif category:
        category_full = f"{event_type} → {category}"
    else:
        category_full = event_type

    report = f"""
✅ Отчет заполнен успешно!

📍 Категория: {category_full}

📋 Информация о мероприятии:

1️⃣ Название: {data.get('name', 'Не указано')}
2️⃣ Место проведения: {data.get('location', 'Не указано')}
3️⃣ Дата проведения: {data.get('date', 'Не указано')}
4️⃣ Результат: {data.get('result', 'Не указано')}
5️⃣ Количество участников: {data.get('participants', 'Не указано')}
6️⃣ Краткое описание: {data.get('description', 'Не указано')}
7️⃣ Ссылка: {data.get('link', 'Не указано')}
8️⃣ Фото: {'Приложено ' + str(photo_count) + ' шт.' if photo_count else 'Не приложено'}

👤 Ответственный/заполнитель: {user_info}
"""

    if photo_count > 1:
        media_group = []
        for idx, photo_id in enumerate(photos):
            if idx == 0:
                media_group.append(
                    InputMediaPhoto(
                        media=photo_id,
                        caption=report
                    )
                )
            else:
                media_group.append(InputMediaPhoto(media=photo_id))

        # Пользователю
        await message.answer_media_group(media_group)
        # Руководителю (если задан чат)
        if MANAGER_CHAT_ID:
            # Нужна новая коллекция, чтобы не шарить объекты с подписью
            mg = []
            for idx, photo_id in enumerate(photos):
                if idx == 0:
                    mg.append(
                        InputMediaPhoto(
                            media=photo_id,
                            caption=report,
                            parse_mode="HTML"
                        )
                    )
                else:
                    mg.append(InputMediaPhoto(media=photo_id))
            try:
                await bot.send_media_group(chat_id=MANAGER_CHAT_ID, media=mg)
            except Exception as e:
                logger.warning(f"Не удалось отправить альбом руководителю: {e}")
    elif photo_count == 1:
        # Пользователю
        await message.answer_photo(photos[0], caption=report)
        # Руководителю (если задан чат)
        if MANAGER_CHAT_ID:
            try:
                await bot.send_photo(MANAGER_CHAT_ID, photos[0], caption=report)
            except Exception as e:
                logger.warning(f"Не удалось отправить фото руководителю: {e}")
    else:
        # Пользователю
        await message.answer(report)
        # Руководителю (если задан чат)
        if MANAGER_CHAT_ID:
            try:
                await bot.send_message(chat_id=MANAGER_CHAT_ID, text=report)
            except Exception as e:
                logger.warning(f"Не удалось отправить сообщение руководителю: {e}")

    await state.clear()

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Создать новый отчет",
                    callback_data=MenuCallback(action="create_report").pack()
                )
            ]
        ]
    )
    await message.answer("Хотите создать еще один отчет?", reply_markup=keyboard)


@dp.message(CommandStart())
async def cmd_start(message: Message):
    """
    Обработчик команды /start
    """
    # Создаем главную кнопку
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Создать отчет",
                    callback_data=MenuCallback(action="create_report").pack()
                )
            ]
        ]
    )
    
    await message.answer(
        f"Привет, {message.from_user.first_name}!\n"
        f"Что будем делать?",
        reply_markup=keyboard
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    """
    Обработчик команды /help
    """
    help_text = """
Доступные команды:
/start - Начать работу с ботом
/help - Показать это сообщение
/menu - Показать меню

Это основа бота, логика будет добавлена по порядку.
    """
    await message.answer(help_text)


@dp.message(Command("menu"))
async def cmd_menu(message: Message):
    """
    Обработчик команды /menu
    """
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Создать отчет",
                    callback_data=MenuCallback(action="create_report").pack()
                )
            ]
        ]
    )
    
    await message.answer("Выберите действие:", reply_markup=keyboard)


@dp.message(Command("chatid"))
async def cmd_chatid(message: Message):
    """
    Возвращает ID текущего чата
    """
    await message.answer(f"chat_id: {message.chat.id}")



@dp.callback_query()
async def handle_all_callbacks(callback: CallbackQuery, state: FSMContext):
    """
    Универсальный обработчик для всех callback
    """
    if not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) < 2 or parts[0] != "menu":
        await callback.answer()
        return

    action = parts[1]
    sub_action = parts[2] if len(parts) > 2 else None

    if sub_action in ("", "None", None):
        sub_action = None

    if action == "create_report":
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Выездные мероприятия",
                        callback_data=MenuCallback(action="field_events").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Районные",
                        callback_data=MenuCallback(action="district_events").pack()
                    )
                ]
            ]
        )
        await callback.answer()
        await callback.message.answer("Выберите тип мероприятия:", reply_markup=keyboard)

    elif action == "field_events" and sub_action is None:
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="ГТО",
                        callback_data=MenuCallback(action="field_events", sub_action="gto").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Секции",
                        callback_data=MenuCallback(action="field_events", sub_action="sections").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Физкультурно-оздоровительные выезды",
                        callback_data=MenuCallback(action="field_events", sub_action="recreational_trips").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Сборная района, команды ЦФКСиЗ, иные турниры",
                        callback_data=MenuCallback(action="field_events", sub_action="district_teams").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Спартакиады",
                        callback_data=MenuCallback(action="field_events", sub_action="spartakiads").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="↩️ Вернуться",
                        callback_data=MenuCallback(action="create_report").pack()
                    )
                ]
            ]
        )
        await callback.answer()
        await callback.message.answer("Выберите категорию выездного мероприятия:", reply_markup=keyboard)

    elif action == "district_events" and sub_action is None:
        await callback.answer()
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="ОПСММ",
                        callback_data=MenuCallback(action="district_events", sub_action="opsmm").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="ГТО",
                        callback_data=MenuCallback(action="district_events", sub_action="gto").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="СЕКЦИИ",
                        callback_data=MenuCallback(action="district_events", sub_action="sections").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Внутредворовые площадки",
                        callback_data=MenuCallback(action="district_events", sub_action="yard_playgrounds").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="РДМ",
                        callback_data=MenuCallback(action="district_events", sub_action="rdm").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="↩️ Вернуться",
                        callback_data=MenuCallback(action="create_report").pack()
                    )
                ]
            ]
        )
        await callback.message.answer("Выберите категорию районного мероприятия:", reply_markup=keyboard)

    elif action == "field_events" and sub_action == "spartakiads":
        await callback.answer()
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="РДМ",
                        callback_data=MenuCallback(action="spartakiads", sub_action="rdm").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="ОВЗ",
                        callback_data=MenuCallback(action="spartakiads", sub_action="ovz").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="КДН",
                        callback_data=MenuCallback(action="spartakiads", sub_action="kdn").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Серебрянный возраст",
                        callback_data=MenuCallback(action="spartakiads", sub_action="silver_age").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Семейные команды",
                        callback_data=MenuCallback(action="spartakiads", sub_action="family_teams").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Трудовые коллективы",
                        callback_data=MenuCallback(action="spartakiads", sub_action="work_collectives").pack()
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="↩️ Вернуться",
                        callback_data=MenuCallback(action="field_events").pack()
                    )
                ]
            ]
        )
        await callback.message.answer("Выберите вид спартакиады:", reply_markup=keyboard)

    elif action == "field_events" and sub_action:
        field_category_names = {
            "gto": "ГТО",
            "sections": "Секции",
            "recreational_trips": "Физкультурно-оздоровительные выезды",
            "district_teams": "Сборная района, команды ЦФКСиЗ, иные турниры",
        }
        category_name = field_category_names.get(sub_action, sub_action.replace('_', ' ').title())
        await callback.answer(f"Выбрано: {category_name}")

        await state.update_data(
            category=category_name,
            type="Выездные мероприятия",
            event_type_display="Выездные мероприятия"
        )

        await callback.message.answer(
            f"✅ Выбрано: {category_name}\n\n"
            "Пожалуйста, ответьте на несколько вопросов:\n\n"
            "1️⃣ Название мероприятия\n"
            "Введите название мероприятия:"
        )
        await state.set_state(ReportStates.waiting_for_name)

    elif action == "district_events" and sub_action:
        district_names = {
            "opsmm": "ОПСММ",
            "gto": "ГТО",
            "sections": "СЕКЦИИ",
            "yard_playgrounds": "Внутредворовые площадки",
            "rdm": "РДМ"
        }

        if sub_action in district_names:
            district_name = district_names[sub_action]
            await callback.answer(f"Выбрано: {district_name}")

            await state.update_data(
                category=district_name,
                type="Районные",
                event_type_display="Районные"
            )

            await callback.message.answer(
                f"✅ Выбрано: {district_name}\n\n"
                "Пожалуйста, ответьте на несколько вопросов:\n\n"
                "1️⃣ Название мероприятия\n"
                "Введите название мероприятия:"
            )
            await state.set_state(ReportStates.waiting_for_name)
        else:
            await callback.answer()

    elif action == "spartakiads" and sub_action:
        spartakiad_names = {
            "rdm": "РДМ",
            "ovz": "ОВЗ",
            "kdn": "КДН",
            "silver_age": "Серебрянный возраст",
            "family_teams": "Семейные команды",
            "work_collectives": "Трудовые коллективы"
        }

        spartakiad_name = spartakiad_names.get(sub_action, sub_action.replace('_', ' ').title())

        if sub_action in spartakiad_names:
            await callback.answer(f"Выбрано: {spartakiad_name}")

            await state.update_data(
                category="Спартакиады",
                sub_category=spartakiad_name,
                type="Выездные мероприятия",
                event_type_display="Выездные мероприятия"
            )

            await callback.message.answer(
                f"✅ Выбрано: Спартакиады → {spartakiad_name}\n\n"
                "Пожалуйста, ответьте на несколько вопросов:\n\n"
                "1️⃣ Название мероприятия\n"
                "Введите название мероприятия:"
            )
            await state.set_state(ReportStates.waiting_for_name)
        else:
            await callback.answer()

    elif action == "skip_link":
        await callback.answer("Ссылка пропущена")
        await callback.message.edit_reply_markup(reply_markup=None)
        current_state = await state.get_state()

        if current_state == ReportStates.waiting_for_link.state:
            await state.update_data(link='Не указано', photos=[])
            await state.set_state(ReportStates.waiting_for_photo)
            await callback.message.answer(
                "✅ Ссылка: Не указано\n\n"
                "8️⃣ Фото\n"
                "Отправьте до 10 фотографий мероприятия по очереди.\n"
                "По завершении напишите 'готово' или 'пропустить' для пропуска."
            )
        else:
            await callback.message.answer("Сейчас не требуется пропуск ссылки.")

    else:
        await callback.answer()




# Обработчик для ответа на вопрос "Название"
@dp.message(ReportStates.waiting_for_name)
async def process_name(message: Message, state: FSMContext):
    """
    Обработчик ввода названия мероприятия
    """
    name = message.text
    await state.update_data(name=name)
    await state.set_state(ReportStates.waiting_for_location)
    await message.answer(
        f"✅ Название: {name}\n\n"
        "2️⃣ Место проведения\n"
        "Введите место проведения мероприятия:"
    )


# Обработчик для ответа на вопрос "Место проведения"
@dp.message(ReportStates.waiting_for_location)
async def process_location(message: Message, state: FSMContext):
    """
    Обработчик ввода места проведения
    """
    location = message.text
    await state.update_data(location=location)
    await state.set_state(ReportStates.waiting_for_date)
    await message.answer(
        f"✅ Место проведения: {location}\n\n"
        "3️⃣ Дата проведения\n"
        "Введите дату проведения (например, 25.10.2024):"
    )


# Обработчик для ответа на вопрос "Дата"
@dp.message(ReportStates.waiting_for_date)
async def process_date(message: Message, state: FSMContext):
    """
    Обработчик ввода даты проведения
    """
    date = message.text
    await state.update_data(date=date)
    await state.set_state(ReportStates.waiting_for_result)
    await message.answer(
        f"✅ Дата проведения: {date}\n\n"
        "4️⃣ Результат\n"
        "Опишите результат мероприятия:"
    )


# Обработчик для ответа на вопрос "Результат"
@dp.message(ReportStates.waiting_for_result)
async def process_result(message: Message, state: FSMContext):
    """
    Обработчик ввода результата
    """
    result = message.text
    await state.update_data(result=result)
    await state.set_state(ReportStates.waiting_for_participants)
    await message.answer(
        f"✅ Результат: {result}\n\n"
        "5️⃣ Количество участников\n"
        "Введите количество участников (число):"
    )


# Обработчик для ответа на вопрос "Количество участников"
@dp.message(ReportStates.waiting_for_participants)
async def process_participants(message: Message, state: FSMContext):
    """
    Обработчик ввода количества участников
    """
    participants = message.text
    await state.update_data(participants=participants)
    await state.set_state(ReportStates.waiting_for_description)
    await message.answer(
        f"✅ Количество участников: {participants}\n\n"
        "6️⃣ Краткое описание\n"
        "Введите краткое описание мероприятия:"
    )


# Обработчик для ответа на вопрос "Описание"
@dp.message(ReportStates.waiting_for_description)
async def process_description(message: Message, state: FSMContext):
    """
    Обработчик ввода описания
    """
    description = message.text
    await state.update_data(description=description)
    await state.set_state(ReportStates.waiting_for_link)
    await message.answer(
        f"✅ Краткое описание: {description}\n\n"
        "7️⃣ Ссылка на организаторов\n"
        "Введите ссылку ВК или сайт на организаторов (или 'пропустить'):",
        reply_markup=SKIP_LINK_MARKUP
    )


# Обработчик для ответа на вопрос "Ссылка"
@dp.message(ReportStates.waiting_for_link)
async def process_link(message: Message, state: FSMContext):
    """
    Обработчик ввода ссылки
    """
    link = message.text if message.text.lower() != 'пропустить' else 'Не указано'
    await state.update_data(link=link, photos=[])
    await state.set_state(ReportStates.waiting_for_photo)
    await message.answer(
        f"✅ Ссылка: {link}\n\n"
        "8️⃣ Фото\n"
        "Отправьте до 10 фотографий мероприятия по очереди.\n"
        "По завершении напишите 'готово' или 'пропустить' для пропуска."
    )


# Обработчик для ответа на вопрос "Фото"
@dp.message(ReportStates.waiting_for_photo)
async def process_photo(message: Message, state: FSMContext):
    """
    Обработчик загрузки фото
    """
    data = await state.get_data()
    photos = data.get('photos', []) or []

    if message.photo:
        if len(photos) >= 10:
            await message.answer("Вы уже загрузили 10 фотографий. Напишите 'готово', чтобы завершить формирование отчета.")
            return

        photo_id = message.photo[-1].file_id
        photos.append(photo_id)
        await state.update_data(photos=photos)

        if len(photos) >= 10:
            await message.answer("📸 Добавлено 10/10 фото. Напишите 'готово', чтобы сформировать отчет.")
        else:
            await message.answer(
                f"📸 Фото {len(photos)} сохранено. "
                "Отправьте еще или напишите 'готово', когда закончите. "
                "Если хотите завершить без фото, напишите 'пропустить'."
            )
        return

    if message.text:
        text = message.text.strip().lower()

        if text == 'пропустить':
            if photos:
                await message.answer("Вы уже добавили фотографии. Напишите 'готово', чтобы завершить, или продолжайте отправлять фото.")
                return
            await state.update_data(photos=[])
            await finalize_report(message, state)
            return

        if text == 'готово':
            await state.update_data(photos=photos)
            await finalize_report(message, state)
            return

    await message.answer("Пожалуйста, отправьте фото, напишите 'готово' после загрузки или 'пропустить', чтобы завершить без фото.")


@dp.message()
async def echo_handler(message: Message, state: FSMContext):
    """
    Обработчик всех остальных сообщений
    """
    # Не отвечаем на каждое сообщение в группах/супергруппах
    if message.chat and getattr(message.chat, "type", None) in ("group", "supergroup", "channel"):
        return

    current_state = await state.get_state()
    if current_state:
        await message.answer("Пожалуйста, ответьте на текущий вопрос или отправьте 'отмена' для отмены заполнения формы.")
    else:
        await message.answer(f"Вы написали: {message.text}")


async def main():
    """
    Основная функция для запуска бота
    """
    logger.info("Запуск бота...")
    
    # Удаляем webhook и опрашиваем API
    await bot.delete_webhook(drop_pending_updates=True)
    
    # Запускаем polling
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен пользователем")
    except Exception as e:
        logger.error(f"Ошибка при запуске бота: {e}")

