import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Dict

from django.utils.html import strip_tags
from telegram import ReplyKeyboardMarkup, ReplyKeyboardRemove, Update
from telegram.ext import CallbackContext, ConversationHandler, CommandHandler, MessageHandler, filters

from bot.decorators import ensure_fresh_db_connection
from bot.handlers.common import get_club_user
from helpdeskbot import config
from helpdeskbot.help_desk_common import get_channel_message_link, send_message, send_reply
from helpdeskbot.models import Question, HelpDeskUser
from helpdeskbot.room import get_rooms
from notifications.telegram.common import render_html_message

log = logging.getLogger(__name__)


class State(Enum):
    REQUEST_FOR_INPUT = auto()
    INPUT_RESPONSE = auto()
    FINISH_REVIEW = auto()


class ReviewKeyboard(Enum):
    CREATE = "✅ Publish"
    EDIT = "⏮️ Edit"
    CANCEL = "❌ Cancel"


start_markup = ReplyKeyboardMarkup(
    [["/start"]], resize_keyboard=True
)

review_markup = ReplyKeyboardMarkup([
    [ReviewKeyboard.CREATE.value, ReviewKeyboard.EDIT.value],
    [ReviewKeyboard.CANCEL.value]
])


class QuestionKeyboard(Enum):
    TITLE = "👉 Title"
    BODY = "📝 Question text"
    ROOM = "💬 Choose a room"
    CANCEL = "❌ Cancel"
    REVIEW = "✅ Post"


question_markup = ReplyKeyboardMarkup([
    [QuestionKeyboard.TITLE.value],
    [QuestionKeyboard.BODY.value],
    [QuestionKeyboard.ROOM.value],
    [QuestionKeyboard.CANCEL.value, QuestionKeyboard.REVIEW.value],
])

# It can be either a keyboard key, or the input text from the user
CUR_FIELD_KEY = "cur_field"
DO_NOT_SEND_ROOM = "❌ No room"

rooms = {f"{strip_tags(r.icon)} {r.title}": r for r in get_rooms()}


def get_rooms_markup() -> list:
    room_names = list(rooms.keys())
    room_names.append(DO_NOT_SEND_ROOM)
    num_columns = 2
    return [room_names[i:i + num_columns] for i in range(0, len(room_names), num_columns)]


room_choose_markup = ReplyKeyboardMarkup(get_rooms_markup())

hyperlink_format = "<a href=\"{href}\">{text}</a>".format


@dataclass
class QuestionDto:
    title: str
    body: str
    room: str = ""

    @classmethod
    def from_user_data(cls, user_data: Dict[str, str]) -> "QuestionDto":
        return QuestionDto(
            title=user_data.get(QuestionKeyboard.TITLE.value, ""),
            body=user_data.get(QuestionKeyboard.BODY.value, ""),
            room=user_data.get(QuestionKeyboard.ROOM.value, "")
            if user_data.get(QuestionKeyboard.ROOM.value, "") != DO_NOT_SEND_ROOM
            else None
        )

    def to_json(self):
        return {
            "title": self.title,
            "body": self.body,
            "room": self.room,
        }


@ensure_fresh_db_connection
async def start(update: Update, context: CallbackContext) -> State:
    user = await get_club_user(update)
    if not user:
        return ConversationHandler.END

    help_desk_user_ban = HelpDeskUser.objects.filter(user=user).first()
    if help_desk_user_ban and help_desk_user_ban.is_banned:
        await send_reply(update, "🙈 You've been banned from using the Help Desk")
        return ConversationHandler.END

    if not user.is_moderator:
        question_count_24h = Question.objects.filter(user=user) \
            .filter(created_at__gte=datetime.utcnow() - timedelta(hours=24)) \
            .count()

        if question_count_24h >= config.DAILY_QUESTION_LIMIT:
            await send_reply(update, "🙅‍♂️ Oops, looks like you've hit your daily question limit. Come back tomorrow!")
            return ConversationHandler.END

    context.user_data.clear()

    await send_reply(
        update,
        render_html_message("helpdeskbot_welcome.html", user=user),
        reply_markup=question_markup,
    )

    return State.REQUEST_FOR_INPUT


async def input_response(update: Update, context: CallbackContext) -> State:
    user_data = context.user_data
    text = update.message.text
    field = user_data[CUR_FIELD_KEY]
    user_data[field] = text
    del user_data[CUR_FIELD_KEY]

    await send_reply(
        update,
        "Got it 👌 What's next?",
        reply_markup=question_markup,
    )

    return State.REQUEST_FOR_INPUT


async def request_title_value(update: Update, context: CallbackContext) -> State:
    context.user_data[CUR_FIELD_KEY] = QuestionKeyboard.TITLE.value
    await send_reply(
        update,
        f"Enter your question's title. Try to keep it short and clear. "
        f"Maximum {config.QUESTION_TITLE_MAX_LEN} characters.",
        reply_markup=ReplyKeyboardRemove()
    )

    return State.INPUT_RESPONSE


async def request_body_value(update: Update, context: CallbackContext) -> State:
    context.user_data[CUR_FIELD_KEY] = QuestionKeyboard.BODY.value
    await send_reply(
        update,
        f"Enter your question. Give as much detail and context as you can. "
        f"For example, your city/country and the solutions you've already tried.",
        reply_markup=ReplyKeyboardRemove()
    )

    return State.INPUT_RESPONSE


async def request_room_choose(update: Update, context: CallbackContext) -> State:
    context.user_data[CUR_FIELD_KEY] = QuestionKeyboard.ROOM.value
    await send_reply(
        update,
        "Choose a chat where the bot will repost your question. "
        "It's optional, but it increases the chance someone there knows the answer.",
        reply_markup=room_choose_markup,
    )
    return State.INPUT_RESPONSE


async def cancel_question(update: Update, context: CallbackContext) -> State:
    await send_reply(
        update,
        "🫡 Question cancelled. You can start over: /start",
        reply_markup=start_markup,
    )
    return ConversationHandler.END


@ensure_fresh_db_connection
async def review_question(update: Update, context: CallbackContext) -> State:
    data = QuestionDto.from_user_data(context.user_data)

    if not data.title or not data.body:
        await send_reply(update, "☝️ The title and question text are required")
        return await edit_question(update, context)

    if len(data.title) > config.QUESTION_TITLE_MAX_LEN:
        await send_reply(
            update,
            f"😬 The title can't be longer than {config.QUESTION_TITLE_MAX_LEN} characters "
            f"(yours is {len(data.title)})"
        )
        return await edit_question(update, context)

    if len(data.body) > config.QUESTION_BODY_MAX_LEN:
        await send_reply(
            update,
            f"😬 The question text can't be longer than {config.QUESTION_BODY_MAX_LEN} characters "
            f"(yours is {len(data.body)})"
        )
        return await edit_question(update, context)

    await send_reply(
        update,
        "<b>Your question is ready, let's check that everything is right ⬇️</b>\n\n" + render_html_message(
            "helpdeskbot_question_in_channel.html",
            question=data,
            user=await get_club_user(update),
            telegram_user=update.effective_user,
        ),
        reply_markup=review_markup,
    )
    return State.FINISH_REVIEW


async def publish_question(update: Update, user_data: Dict[str, str]) -> str | None:
    user = await get_club_user(update)
    if not user:
        return None

    data = QuestionDto.from_user_data(user_data)
    room = rooms[data.room] if data.room else None

    question = Question(
        user=user,
        json_text=data.to_json()
    )

    bot = update.get_bot()

    channel_message = await send_message(
        bot,
        chat_id=config.TELEGRAM_HELP_DESK_BOT_QUESTION_CHANNEL_ID,
        text=render_html_message(
            "helpdeskbot_question_in_channel.html",
            question=data,
            room=room,
            user=user,
            telegram_user=update.effective_user,
        )
    )

    question.channel_msg_id = channel_message.message_id
    question.save()

    if room and room.chat_id:
        try:
            room_message = await send_message(
                bot,
                chat_id=room.chat_id,
                text=render_html_message(
                    "helpdeskbot_question_in_room.html",
                    question=data,
                    room=room,
                    user=user,
                    telegram_user=update.effective_user,
                    channel_message_link=get_channel_message_link(channel_message.message_id),
                )
            )

            question.room = room
            question.room_chat_msg_id = room_message.message_id
            question.save()
        except Exception as ex:
            log.warning(f"Failed to send message to room: {data.room}. Pls add bot there.", exc_info=ex)

    return get_channel_message_link(channel_message.message_id)


async def edit_question(update: Update, context: CallbackContext) -> State:
    await send_reply(
        update,
        "Okay, what are we editing?",
        reply_markup=question_markup,
    )
    return State.REQUEST_FOR_INPUT


@ensure_fresh_db_connection
async def finish_review(update: Update, context: CallbackContext) -> State:
    user_data = context.user_data
    text = update.message.text

    if text == ReviewKeyboard.CREATE.value:
        link = await publish_question(update, user_data)
        if not link:
            return ConversationHandler.END
        await send_reply(
            update,
            f"🎉 Question published: <a href=\"{link}\">link and answers in the channel</a>",
            reply_markup=start_markup,
        )
        return ConversationHandler.END

    elif text == ReviewKeyboard.EDIT.value:
        return await edit_question(update, context)

    else:
        await send_reply(
            update,
            f"😱 Unexpected command. We can start over: /start",
            reply_markup=start_markup
        )
        return ConversationHandler.END


async def fallback(update: Update, context: CallbackContext) -> State:
    await send_reply(
        update,
        "You didn't choose an action. Please tap one of the menu items 👇",
        reply_markup=question_markup,
    )
    return State.REQUEST_FOR_INPUT


async def error_fallback(update: Update, context: CallbackContext) -> int:
    await send_reply(
        update,
        "Something went wrong. You'll have to start over: /start"
    )
    return ConversationHandler.END


class QuestionHandler(ConversationHandler):
    def __init__(self, command):
        super().__init__(
            entry_points=[
                CommandHandler(command, start, filters=filters.ChatType.PRIVATE)
            ],
            states={
                State.REQUEST_FOR_INPUT: [
                    MessageHandler(
                        filters.ChatType.PRIVATE & filters.Regex(f"^{QuestionKeyboard.TITLE.value}$"),
                        request_title_value
                    ),
                    MessageHandler(
                        filters.ChatType.PRIVATE & filters.Regex(f"^{QuestionKeyboard.BODY.value}$"),
                        request_body_value
                    ),
                    MessageHandler(
                        filters.ChatType.PRIVATE & filters.Regex(f"^{QuestionKeyboard.ROOM.value}$"),
                        request_room_choose
                    ),
                    MessageHandler(
                        filters.Regex(
                            f"^{QuestionKeyboard.CANCEL.value}|{ReviewKeyboard.CANCEL.value}$"
                        ),
                        cancel_question
                    ),
                    MessageHandler(
                        filters.ChatType.PRIVATE & filters.Regex(f"^{QuestionKeyboard.REVIEW.value}$"),
                        review_question
                    ),
                    MessageHandler(
                        filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
                        fallback
                    ),
                    CommandHandler("start", start, filters=filters.ChatType.PRIVATE),
                ],
                State.INPUT_RESPONSE: [
                    MessageHandler(
                        filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
                        input_response,
                    ),
                ],
                State.FINISH_REVIEW: [
                    MessageHandler(
                        filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
                        finish_review,
                    )
                ]
            },
            fallbacks=[MessageHandler(filters.ALL, error_fallback)],
        )


@ensure_fresh_db_connection
async def update_discussion_message_id(update: Update) -> None:
    if not update.message or not update.message.forward_origin:
        return

    channel_msg_id = update.message.forward_origin.message_id
    discussion_msg_id = update.message.message_id

    question = Question.objects.filter(channel_msg_id=channel_msg_id).first()
    if not question:
        return

    question.discussion_msg_id = discussion_msg_id
    question.save()
