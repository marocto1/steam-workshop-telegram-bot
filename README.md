# Steam Workshop Telegram Bot

Telegram-бот принимает ссылку на Steam Workshop Collection, скачивает элементы через SteamCMD и отправляет ZIP-архив. Архивы больше лимита Telegram отправляются частями `.part001`, `.part002` и т.д.

## Переменная окружения

- `BOT_TOKEN` — токен, полученный у @BotFather.
- `STEAMCMD_PATH` — путь к SteamCMD (в Docker уже задан).

## Запуск локально

```bash
python -m pip install -r requirements.txt
# Windows PowerShell:
$env:BOT_TOKEN="ВАШ_ТОКЕН"
python bot.py
```

## Render

Репозиторий содержит Dockerfile и render.yaml. Создайте Background Worker из этого репозитория и задайте `BOT_TOKEN` в Environment.

**Важно:** Render Worker требует платный постоянно работающий план; бесплатный план не обеспечивает круглосуточную работу. Большие коллекции требуют достаточно дискового пространства и времени.
