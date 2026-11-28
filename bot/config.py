import re

from django.conf import settings

WELCOME_MESSAGE = """✖️ <b>I'm your personal bot for reliableengineer.club</b>\n
You can reply to comments and posts through me: just reply to a message and I'll repost it to the Club.
That way you can chat in the comments without even opening the site.\n
I also have a silly AI built in that can search and suggest things about the Club.\n
And I know a few commands:
/top - Top happenings in the Club
/random - Read a random post (a decent time killer)
/whois - Look up a profile by Telegram
/horo - Club horoscope
/auth - Link the bot to your Club account
/help - Help"""

ANONYMOUS_MESSAGE = """Hi! We haven't met yet. Link me to your account with the /auth command and the
<a href=\"https://reliableengineer.club/user/me/edit/bot/\">code from your profile</a> separated by a space"""

BOT_MENTION_RE = re.compile(rf"@{settings.TELEGRAM_BOT_URL.rsplit("/", 1).pop()}\b", re.IGNORECASE)

MIN_COMMENT_LEN = 40
SKIP_COMMANDS = ("/skip", "/Skip", "#skip", "#ignore")
COMMENT_EMOJI_RE = re.compile(r"^💬.*")
POST_EMOJI_RE = re.compile(r"^[📝🔗❓💡🏢🤜🤛🗺🗄🔥🏗🙋‍♀️].*")
COMMENT_URL_RE = re.compile(r"https?://reliableengineer.club/[a-zA-Z]+/.+?/#comment-([a-fA-F0-9\-]+)")
POST_URL_RE = re.compile(r"https?://reliableengineer.club/[a-zA-Z]+/(.+?)/")
