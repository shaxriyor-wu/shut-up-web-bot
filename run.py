import asyncio
import logging
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.enums import ChatType
from aiogram.types import Message, ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, ChatMemberUpdated
from aiogram.client.default import DefaultBotProperties

from config import *
from database import *

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
dp = Dispatcher()

class ModerationBot:
    def __init__(self):
        self.forbidden_words = [word.lower() for word in FORBIDDEN_WORDS]
        self.admin_notifications = {}

    def contains_forbidden_word(self, text: str) -> bool:
        if not text:
            return False
        text_lower = text.lower()
        for word in self.forbidden_words:
            if word in text_lower:
                return True
        return False

    def get_violation_count(self, user_id: int) -> int:
        return get_violations_db(user_id)[0]

    def add_violation(self, user_id: int) -> int:
        add_violation_db(user_id)
        return get_violations_db(user_id)[0]

    def get_punishment_duration(self, violation_count: int) -> int:
        if violation_count <= 4:
            return PUNISHMENT_DURATIONS[violation_count - 1]
        else:
            return 0

    async def restrict_user(self, chat_id: int, user_id: int, duration: int) -> bool:
        try:
            permissions = ChatPermissions(
                can_send_messages=False,
                can_send_media_messages=False,
                can_send_polls=False,
                can_send_other_messages=False,
                can_add_web_page_previews=False,
                can_change_info=False,
                can_invite_users=False,
                can_pin_messages=False
            )
            until_date = datetime.now() + timedelta(seconds=duration)
            await bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=user_id,
                permissions=permissions,
                until_date=until_date
            )
            return True
        except Exception as e:
            logger.error(f"Failed to restrict user {user_id} in chat {chat_id}: {e}")
            return False

    async def ban_user(self, chat_id: int, user_id: int) -> bool:
        try:
            await bot.ban_chat_member(chat_id=chat_id, user_id=user_id)
            clear_violations_db(user_id)
            return True
        except Exception as e:
            logger.error(f"Failed to ban user {user_id} in chat {chat_id}: {e}")
            return False

    async def send_private_warning(self, user_id: int, duration: int, violation_count: int) -> bool:
        try:
            message = BLOCKED_MESSAGE_TEMPLATE.format(
                duration=format_duration(duration) if duration else "doimiy",
                count=violation_count
            )
            await bot.send_message(chat_id=user_id, text=message)
            return True
        except Exception as e:
            logger.error(f"Failed to send warning to user {user_id}: {e}")
            return False

    async def send_group_notification(self, chat_id: int, user_id: int, user_name: str, duration: int, violation_count: int) -> None:
        try:
            message = GROUP_NOTIFICATION_TEMPLATE.format(
                user_name=user_name,
                user_id=user_id,
                duration=format_duration(duration) if duration else "doimiy",
                count=violation_count
            )
            notification_msg = await bot.send_message(
                chat_id=chat_id,
                text=message,
                parse_mode="Markdown"
            )
            self.admin_notifications[user_id] = {
                'message_id': notification_msg.message_id,
                'chat_id': chat_id,
                'duration': duration
            }
            if duration:
                asyncio.create_task(self.delete_group_notification_after_unblock(user_id, duration))
        except Exception as e:
            logger.error(f"Failed to send group notification: {e}")

    async def delete_group_notification_after_unblock(self, user_id: int, duration: int) -> None:
        try:
            await asyncio.sleep(duration)
            if user_id in self.admin_notifications:
                notification_data = self.admin_notifications[user_id]
                try:
                    await bot.delete_message(
                        chat_id=notification_data['chat_id'],
                        message_id=notification_data['message_id']
                    )
                except Exception as e:
                    logger.error(f"Failed to delete group notification for user {user_id}: {e}")
                del self.admin_notifications[user_id]
        except Exception as e:
            logger.error(f"Failed to delete group notification for user {user_id}: {e}")

moderation_bot = ModerationBot()
init_db()

# Start command handler (private chat)
@dp.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def handle_start(message: Message):
    add_group_url = f"https://t.me/{(await bot.me()).username}?startgroup=new"
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Guruhga qo‘shish", url=add_group_url)]
        ]
    )
    await message.answer(
        "Bu bot faqat guruhlarda ishlaydi. Meni guruhga qo‘shing.",
        reply_markup=keyboard
    )

# Forbidden word handler (groups)
@dp.message(F.chat.type.in_([ChatType.GROUP, ChatType.SUPERGROUP]))
async def handle_group_message(message: Message):
    if moderation_bot.contains_forbidden_word(message.text or ""):
        user_id = message.from_user.id
        chat_id = message.chat.id
        user_name = message.from_user.full_name or message.from_user.username or f"User {user_id}"
        violation_count = moderation_bot.add_violation(user_id)
        try:
            await message.delete()
        except Exception as e:
            logger.error(f"Habar o'chirishda xatolik: {e}")
            print(f"Habar o'chirishda xatolik: {e}")
        if violation_count >= 5:
            await moderation_bot.ban_user(chat_id, user_id)
            await moderation_bot.send_group_notification(chat_id, user_id, user_name, 0, violation_count)
            await moderation_bot.send_private_warning(user_id, 0, violation_count)
            return
        duration = moderation_bot.get_punishment_duration(violation_count)
        if await moderation_bot.restrict_user(chat_id, user_id, duration):
            asyncio.create_task(
                moderation_bot.send_group_notification(chat_id, user_id, user_name, duration, violation_count)
            )
            asyncio.create_task(
                moderation_bot.send_private_warning(user_id, duration, violation_count)
            )

# Bot added to group handler
@dp.chat_member()
async def on_bot_added(event: ChatMemberUpdated):
    if event.new_chat_member.user.id == (await bot.me()).id and event.new_chat_member.status in ("administrator", "member"):
        group_id = event.chat.id
        create_group_table(group_id)
        logger.info(f"Created violations table for group {group_id}")

async def main():
    logger.info("🚀 Telegram moderatsiya boti ishga tushyabdi...")
    try:
        await dp.start_polling(bot)
    except Exception as e:
        logger.error(f"Bot shu xatolik bilan to'xtadi: {e}")
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
