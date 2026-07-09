from __future__ import annotations

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.dispatcher.middlewares.base import BaseMiddleware
import structlog

from src.bots.handlers.commands import (
    handle_collect,
    handle_approve,
    handle_edit,
    handle_pending,
    handle_process,
    handle_publish,
    handle_reject,
    handle_test_push,
    handle_stats,
    parse_manager_chat_ids,
)
from src.core.config import settings
from src.core.db import get_db_session

logger = structlog.get_logger(__name__)


class DbSessionMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):  # type: ignore[override]
        agen = get_db_session()
        session = await anext(agen)
        try:
            data["session"] = session
            return await handler(event, data)
        finally:
            await agen.aclose()


def create_router(manager_chat_ids: set[int] | None = None) -> Router:
    router = Router()
    allowed_chat_ids = manager_chat_ids if manager_chat_ids is not None else parse_manager_chat_ids(
        settings.telegram_manager_chat_ids
    )
    logger.info("telegram.router_created", allowed_chat_ids=sorted(allowed_chat_ids))

    router.message.middleware(DbSessionMiddleware())

    @router.message(Command("pending"))
    async def pending_handler(message: Message, session) -> None:
        logger.info("telegram.command.pending", chat_id=message.chat.id if message.chat else None)
        await handle_pending(message, session, allowed_chat_ids)

    @router.message(Command("approve"))
    async def approve_handler(message: Message, session) -> None:
        logger.info("telegram.command.approve", text=message.text, chat_id=message.chat.id if message.chat else None)
        await handle_approve(message, session, allowed_chat_ids)

    @router.message(Command("reject"))
    async def reject_handler(message: Message, session) -> None:
        logger.info("telegram.command.reject", text=message.text, chat_id=message.chat.id if message.chat else None)
        await handle_reject(message, session, allowed_chat_ids)

    @router.message(Command("edit"))
    async def edit_handler(message: Message, session) -> None:
        logger.info("telegram.command.edit", text=message.text, chat_id=message.chat.id if message.chat else None)
        await handle_edit(message, session, allowed_chat_ids)

    @router.message(Command("stats"))
    async def stats_handler(message: Message, session) -> None:
        logger.info("telegram.command.stats", chat_id=message.chat.id if message.chat else None)
        await handle_stats(message, session, allowed_chat_ids)

    @router.message(Command("collect"))
    async def collect_handler(message: Message, session) -> None:
        logger.info("telegram.command.collect", text=message.text, chat_id=message.chat.id if message.chat else None)
        await handle_collect(message, session, allowed_chat_ids)

    @router.message(Command("process"))
    async def process_handler(message: Message, session) -> None:
        logger.info("telegram.command.process", text=message.text, chat_id=message.chat.id if message.chat else None)
        await handle_process(message, session, allowed_chat_ids)

    @router.message(Command("publish"))
    async def publish_handler(message: Message, session) -> None:
        logger.info("telegram.command.publish", text=message.text, chat_id=message.chat.id if message.chat else None)
        await handle_publish(message, session, allowed_chat_ids)

    @router.message(Command("test_push"))
    async def test_push_handler(message: Message, session) -> None:
        logger.info("telegram.command.test_push", text=message.text, chat_id=message.chat.id if message.chat else None)
        await handle_test_push(message, session, allowed_chat_ids)

    return router


def create_dispatcher(manager_chat_ids: set[int] | None = None) -> Dispatcher:
    dispatcher = Dispatcher()
    dispatcher.include_router(create_router(manager_chat_ids))
    return dispatcher


def create_bot() -> Bot:
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
    return Bot(token=settings.telegram_bot_token)


__all__ = ["DbSessionMiddleware", "create_bot", "create_dispatcher", "create_router"]


async def _run_bot() -> None:
    bot = create_bot()
    dp = create_dispatcher()
    logger.info("telegram.bot_starting")
    # Remove any existing webhook to avoid conflict with long-polling
    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("telegram.webhook_deleted")
    await dp.start_polling(bot)


if __name__ == "__main__":
    import asyncio

    asyncio.run(_run_bot())
