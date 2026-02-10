import os
from dotenv import load_dotenv

# Загружаем переменные окружения из .env
load_dotenv()

# Токен бота (получите у @BotFather)
BOT_TOKEN = os.getenv("BOT_TOKEN")

# Проверка наличия токена
if not BOT_TOKEN:
    raise ValueError(
        "BOT_TOKEN не найден! "
        "Создайте файл .env и добавьте туда BOT_TOKEN=ваш_токен"
    )

# ID чата руководителей (можно задать тут или через переменную окружения)
# Если хотите задавать через .env, используйте строку MANAGER_CHAT_ID=...
MANAGER_CHAT_ID = int(os.getenv("MANAGER_CHAT_ID", "-1003411047928"))
