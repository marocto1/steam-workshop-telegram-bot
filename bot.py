import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import requests
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

BOT_TOKEN = os.environ["BOT_TOKEN"]
STEAMCMD_PATH = os.getenv("STEAMCMD_PATH", "/opt/steamcmd/steamcmd.sh")
MAX_TELEGRAM_PART = 48 * 1024 * 1024
STEAM_API = "https://api.steampowered.com/ISteamRemoteStorage"
logging.basicConfig(level=logging.INFO)
busy = asyncio.Lock()


def get_collection(collection_id: str):
    response = requests.post(
        f"{STEAM_API}/GetCollectionDetails/v1/",
        data={"collectioncount": 1, "publishedfileids[0]": collection_id},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()["response"]["collectiondetails"][0]
    if data.get("result") != 1:
        raise ValueError("Steam не смог открыть эту коллекцию. Проверь ссылку и доступность коллекции.")
    return data.get("children", [])


def get_app_id(file_ids):
    response = requests.post(
        f"{STEAM_API}/GetPublishedFileDetails/v1/",
        data={"itemcount": len(file_ids), **{f"publishedfileids[{i}]": x for i, x in enumerate(file_ids)}},
        timeout=60,
    )
    response.raise_for_status()
    details = response.json()["response"]["publishedfiledetails"]
    app_ids = {str(x.get("consumer_app_id")) for x in details if x.get("result") == 1}
    if len(app_ids) != 1:
        raise ValueError("В коллекции должны быть моды только одной игры.")
    return app_ids.pop(), details


def split_file(path: Path, part_size=MAX_TELEGRAM_PART):
    parts = []
    with path.open("rb") as src:
        index = 1
        while True:
            chunk = src.read(part_size)
            if not chunk:
                break
            part = path.parent / f"{path.name}.part{index:03d}"
            part.write_bytes(chunk)
            parts.append(part)
            index += 1
    return parts


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Привет! Отправь ссылку на Steam Workshop Collection.\n"
        "Я скачаю моды через SteamCMD и пришлю архив. Большие архивы будут разбиты на части."
    )


async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    match = re.search(r"(?:\?|&)id=(\d+)", update.message.text or "")
    if not match:
        await update.message.reply_text("Не вижу ID коллекции. Пришли обычную ссылку Steam Workshop Collection.")
        return
    collection_id = match.group(1)

    if busy.locked():
        await update.message.reply_text("Сейчас уже скачивается другая коллекция. Попробуй немного позже.")
        return

    async with busy:
        status = await update.message.reply_text("Получаю список модов из Steam...")
        try:
            children = await asyncio.to_thread(get_collection, collection_id)
            ids = [str(x["publishedfileid"]) for x in children if x.get("publishedfileid")]
            if not ids:
                raise ValueError("В коллекции нет доступных элементов.")
            if len(ids) > 200:
                raise ValueError("В коллекции больше 200 элементов. Пока максимум — 200.")
            app_id, details = await asyncio.to_thread(get_app_id, ids)
            await status.edit_text(f"Нашёл {len(ids)} модов (AppID {app_id}). Скачиваю через SteamCMD...")

            with tempfile.TemporaryDirectory(prefix="workshop_") as tmp:
                root = Path(tmp)
                install_dir = root / "steam"
                install_dir.mkdir()
                cmd = [
                    STEAMCMD_PATH,
                    "+force_install_dir", str(install_dir),
                    "+login", "anonymous",
                ]
                for item_id in ids:
                    cmd += ["+workshop_download_item", app_id, item_id, "validate"]
                cmd += ["+quit"]
                result = await asyncio.to_thread(
                    subprocess.run, cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, timeout=60 * 60
                )
                if result.returncode != 0:
                    tail = (result.stdout or "")[-1800:]
                    raise RuntimeError("SteamCMD завершился с ошибкой:\n" + tail)

                content = install_dir / "steamapps" / "workshop" / "content" / app_id
                if not content.exists() or not any(content.iterdir()):
                    tail = (result.stdout or "")[-1800:]
                    raise RuntimeError("SteamCMD не скачал файлы. Последний вывод:\n" + tail)

                archive = root / f"steam_workshop_{collection_id}.zip"
                with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
                    for folder in content.iterdir():
                        if folder.is_dir():
                            for file in folder.rglob("*"):
                                if file.is_file():
                                    zf.write(file, file.relative_to(content.parent))
                    metadata = {
                        "collection_id": collection_id,
                        "app_id": app_id,
                        "items": ids,
                        "titles": [x.get("title", "") for x in details],
                    }
                    zf.writestr("README_collection.json", json.dumps(metadata, ensure_ascii=False, indent=2))

                if archive.stat().st_size <= MAX_TELEGRAM_PART:
                    await update.message.reply_document(archive.open("rb"), filename=archive.name)
                else:
                    parts = await asyncio.to_thread(split_file, archive)
                    await status.edit_text(
                        f"Архив большой ({archive.stat().st_size // (1024*1024)} МБ). "
                        f"Отправляю {len(parts)} частей. Сохрани все части в одну папку и объедини через 7-Zip."
                    )
                    for part in parts:
                        await update.message.reply_document(part.open("rb"), filename=part.name)
            await status.edit_text("Готово! Коллекция обработана.")
        except Exception as exc:
            logging.exception("Collection processing failed")
            await status.edit_text(f"Ошибка: {str(exc)[:3500]}")


def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link))
    logging.info("Bot started")
    app.run_polling()


if __name__ == "__main__":
    main()
