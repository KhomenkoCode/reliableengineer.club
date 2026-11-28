from telegram import Update
from telegram.constants import ParseMode
from telegram.error import Forbidden
from telegram.ext import CallbackContext

from bot.cache import flush_users_cache, cached_telegram_users
from bot.decorators import ensure_fresh_db_connection
from users.models.user import User


@ensure_fresh_db_connection
async def command_auth(update: Update, context: CallbackContext) -> None:
    if not update.message or not update.message.text or " " not in update.message.text:
        await update.effective_chat.send_message(
            "☝️ You need to send me your secret code. "
            "Write /auth and the code from your "
            "<a href=\"https://reliableengineer.club/user/me/edit/bot/\">Club profile</a> "
            "separated by a space. Just don't post it in public chats!",
            parse_mode=ParseMode.HTML
        )
        return None

    secret_code = update.message.text.split(" ", 1)[1].strip()
    user = User.objects.filter(secret_hash=secret_code).first()

    if not user:
        await update.effective_chat.send_message("No user found with this code")
        return None

    user.telegram_id = update.effective_user.id
    user.telegram_data = {
        "id": update.effective_user.id,
        "username": update.effective_user.username,
        "first_name": update.effective_user.first_name,
        "last_name": update.effective_user.last_name,
        "language_code": update.effective_user.language_code,
    }
    user.save()

    try:
        await update.effective_chat.send_message(f"Great code! Nice to meet you, {user.slug}")
    except Forbidden:
        return None

    await update.message.delete()

    if user.moderation_status != User.MODERATION_STATUS_APPROVED:
        await update.effective_chat.send_message(
            "Now you just need to pass moderation. The bot will start working right after that"
        )

    # Refresh the cache by deleting and requesting it again
    flush_users_cache()
    cached_telegram_users()

    return None
