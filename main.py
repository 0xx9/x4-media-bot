#!/usr/bin/env python3
import asyncio
import logging

import config
from api.telegram import TelegramAPI
from bot.handlers import BotHandlers
from core.downloader import cleanup_download_dir
from db.store import Store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("emarati")


async def _process_updates(api: TelegramAPI, handlers: BotHandlers, offset: int) -> int:
    updates = await api.get_updates(offset, timeout=0)
    for upd in updates:
        upd_id = upd["update_id"]
        try:
            await handlers.handle_update(upd)
            offset = upd_id + 1
            config.save_poll_offset(offset)
        except Exception:
            logger.exception("handler error update_id=%s", upd_id)
            return offset
    return offset


async def run_bot_polling(api: TelegramAPI, handlers: BotHandlers) -> None:
    if not config.TELEGRAM_BOT_TOKEN:
        raise SystemExit("ضع TELEGRAM_BOT_TOKEN في .env")

    me = await api.get_me()
    logger.info("Bot online: @%s — %s", me.get("username"), config.BOT_NAME)
    try:
        await api.set_my_commands([
            {"command": "start", "description": "بدء البوت"},
            {"command": "admin", "description": "لوحة تحكم الأدمن"},
        ])
    except Exception:
        logger.exception("setMyCommands failed")

    offset = config.load_poll_offset()
    start_offset = offset
    if offset:
        logger.info("Processing missed updates from offset %s…", offset)
    while True:
        prev = offset
        offset = await _process_updates(api, handlers, offset)
        pending = await api.get_updates(offset, timeout=0)
        if not pending:
            break
        if offset == prev:
            break
    if offset > start_offset:
        logger.info("Answered missed updates up to offset %s", offset)

    while True:
        try:
            updates = await api.get_updates(offset, timeout=25)
            if not updates:
                continue
            for upd in updates:
                upd_id = upd["update_id"]
                try:
                    await handlers.handle_update(upd)
                    offset = upd_id + 1
                    config.save_poll_offset(offset)
                except Exception:
                    logger.exception("handler error update_id=%s", upd_id)
                    break
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("polling error")
            await asyncio.sleep(2)


async def run_cleanup_loop() -> None:
    while True:
        await asyncio.sleep(1800)
        removed = await asyncio.to_thread(cleanup_download_dir, 1800)
        if removed:
            logger.info("Cleaned %s stale download file(s)", removed)


async def main() -> None:
    removed = cleanup_download_dir(0)
    if removed:
        logger.info("Startup cleanup removed %s old download file(s)", removed)

    api = TelegramAPI()
    await api.start()
    store = Store()
    handlers = BotHandlers(api, store)

    try:
        await asyncio.gather(run_bot_polling(api, handlers), run_cleanup_loop())
    finally:
        await api.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
