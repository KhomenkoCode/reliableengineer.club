import os
from datetime import timedelta, datetime

import sentry_sdk
from dotenv import load_dotenv
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.redis import RedisIntegration

load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SECRET_KEY = os.getenv("SECRET_KEY") or "wow so secret"
DEBUG = (os.getenv("DEBUG") != "false")  # SECURITY WARNING: don't run with debug turned on in production!
TESTS_RUN = True if os.getenv("TESTS_RUN") else False

ALLOWED_HOSTS = ["*", "127.0.0.1", "localhost", "0.0.0.0", "reliableengineer.club"]
INTERNAL_IPS = ["127.0.0.1"]

ADMINS = [
    "club@reliableengineer.club",
    "me@reliableengineer.club",
]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "django.contrib.sitemaps",
    "django.contrib.postgres",
    "club",
    "authn.apps.AuthnConfig",
    "bookmarks.apps.BookmarksConfig",
    "comments.apps.CommentsConfig",
    "landing.apps.LandingConfig",
    "payments.apps.PaymentsConfig",
    "posts.apps.PostsConfig",
    "users.apps.UsersConfig",
    "map.apps.MapConfig",
    "notifications.apps.NotificationsConfig",
    "search.apps.SearchConfig",
    "gdpr.apps.GdprConfig",
    "badges.apps.BadgesConfig",
    "tags.apps.TagsConfig",
    "rooms.apps.RoomsConfig",
    "misc.apps.MiscConfig",
    "godmode.apps.GodmodeConfig",
    "invites.apps.InvitesConfig",
    "tickets.apps.TicketsConfig",
    "clickers.apps.ClickersConfig",
    "ai.apps.AiConfig",
    "simple_history",
    "django_q",
    "django_vite",
    "helpdeskbot.apps.HelpDeskBotConfig",
]

MIDDLEWARE = [
    "club.middleware.CrashLoggingMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "club.middleware.me",
    "club.middleware.ExceptionMiddleware",
]

ROOT_URLCONF = "club.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            os.path.join(BASE_DIR, "helpdeskbot/templates"),
            os.path.join(BASE_DIR, "templates"),
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "club.context_processors.settings_processor",
                "club.context_processors.features_processor",
                "users.context_processors.users.me",
                "posts.context_processors.feed.rooms",
                "posts.context_processors.feed.ordering",
            ],
        },
    }
]

WSGI_APPLICATION = "club.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "class": "logging.StreamHandler"
        },
    },
    "loggers": {
        "": {  # "catch all" loggers by referencing it with the empty string
            "handlers": ["console"],
            "level": "DEBUG" if DEBUG else "INFO",
        },
    },
}

# Database
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB") or "vas3k_club",
        "USER": os.getenv("POSTGRES_USER") or "postgres",
        "PASSWORD": os.getenv("POSTGRES_PASSWORD") or "",
        "HOST": os.getenv("POSTGRES_HOST") or "localhost",
        "PORT": os.getenv("POSTGRES_PORT") or 5432,
        "DISABLE_SERVER_SIDE_CURSORS": os.getenv(
            "POSTGRES_DISABLE_SERVER_SIDE_CURSORS", "0"
        ).strip().lower() in {"1", "true", "yes", "on"},
    }
}

if TESTS_RUN:
    # Persistent connections break test DB teardown
    DATABASES["default"]["CONN_MAX_AGE"] = 0
    DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
elif os.getenv("POSTGRES_USE_POOLING", "0").strip().lower() in {"1", "true", "yes", "on"}:
    # Pooling is opt-in; "0", "false", and an unset flag leave it disabled.
    DATABASES["default"]["CONN_MAX_AGE"] = 0
    # Check connections on checkout so a database restart does not hand out stale sockets.
    DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
    DATABASES["default"]["OPTIONS"] = {
        "pool": {
            "min_size": 0,
            "max_size": 2,  # keep small: one pool per gunicorn worker process
            "timeout": 10,  # fail in 10 sec under load
            "max_idle": 300,  # close idle after 5 min
        }
    }
else:
    # Reuse connections inside each worker (0 was opening a new PG connection per request)
    DATABASES["default"]["CONN_MAX_AGE"] = int(os.getenv("POSTGRES_CONN_MAX_AGE") or 60)
    DATABASES["default"]["CONN_HEALTH_CHECKS"] = True


# Internationalization

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = False

# Prefer HTTPS when urlize expands scheme-less URLs
URLIZE_ASSUME_HTTPS = True

# Static files (CSS, JavaScript, Images)

STATIC_URL = "/static/"
STATICFILES_DIRS = [os.path.join(BASE_DIR, "frontend/static")]

# Task queue (django-q)

REDIS_HOST = os.getenv("REDIS_HOST") or "localhost"
REDIS_PORT = os.getenv("REDIS_PORT") or 6379
Q_CLUSTER = {
    "name": "vas3k_club",
    "workers": 2,
    "recycle": 100,
    "timeout": 300,
    "retry": 360,
    "compress": True,
    "save_limit": 250,
    "queue_limit": 200,
    "redis": {
        "host": REDIS_HOST,
        "port": REDIS_PORT,
        "db": os.getenv("REDIS_DB") or 0
    }
}

# Redis cache

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": f"redis://{REDIS_HOST}:{REDIS_PORT}/1",
        "TIMEOUT": 3600,  # 5 hours max
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "IGNORE_EXCEPTIONS": True,
        }
    }
}

LANDING_CACHE_TIMEOUT = 60 * 60 * 24  # 24 hours

# Email

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.getenv("EMAIL_HOST", "email-smtp.eu-central-1.amazonaws.com")
EMAIL_PORT = os.getenv("EMAIL_PORT", 587)
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 30
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "reliableengineer.club <club@reliableengineer.club>")

if DEBUG and not EMAIL_HOST_USER:
    # without SMTP credentials local emails (login codes included) are printed to the queue worker log
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# App

APP_HOST = os.environ.get("APP_HOST") or "http://127.0.0.1:8000"
LAUNCH_DATE = datetime(2020, 4, 13)

AUTH_CODE_LENGTH = 6
AUTH_CODE_EXPIRATION_TIMEDELTA = timedelta(minutes=10)
AUTH_MAX_CODE_TIMEDELTA = timedelta(hours=3)
AUTH_MAX_CODE_COUNT = 3
AUTH_MAX_CODE_COUNT_PER_IP = 5
AUTH_MAX_CODE_COUNT_TOTAL = 100
AUTH_MAX_CODE_ATTEMPTS = 3

NOTIFICATION_TOKEN_EXPIRATION_TIMEDELTA = timedelta(weeks=6)

DEFAULT_PAGE_SIZE = 70
SEARCH_PAGE_SIZE = 25
PEOPLE_PAGE_SIZE = 18
PROFILE_COMMENTS_PAGE_SIZE = 100
PROFILE_POSTS_PAGE_SIZE = 30
FRIENDS_PAGE_SIZE = 30
PROFILE_BADGES_PAGE_SIZE = 50

COMMUNITY_APPROVE_UPVOTES = 35

GDPR_ARCHIVE_STORAGE_PATH = os.getenv("GDPR_ARCHIVE_STORAGE_PATH") or os.path.join(BASE_DIR, "gdpr/downloads")
GDPR_ARCHIVE_URL = "/downloads/"
GDPR_ARCHIVE_REQUEST_TIMEDELTA = timedelta(hours=6)
GDPR_ARCHIVE_DELETE_TIMEDELTA = timedelta(hours=24)
GDPR_DELETE_CODE_LENGTH = 14
GDPR_DELETE_CONFIRMATION = "I am ready to be deleted forever"
GDPR_DELETE_TIMEDELTA = timedelta(hours=2 * 24)

SENTRY_DSN = os.getenv("SENTRY_DSN")

PATREON_AUTH_URL = "https://www.patreon.com/oauth2/authorize"
PATREON_TOKEN_URL = "https://www.patreon.com/api/oauth2/token"
PATREON_USER_URL = "https://www.patreon.com/api/oauth2/v2/identity"
PATREON_CLIENT_ID = os.getenv("PATREON_CLIENT_ID")
PATREON_CLIENT_SECRET = os.getenv("PATREON_CLIENT_SECRET")
PATREON_REDIRECT_URL = f"{APP_HOST}/auth/patreon_callback/"
PATREON_SCOPE = "identity identity[email]"

JWT_PRIVATE_KEY = (os.getenv("JWT_PRIVATE_KEY") or "").replace("\\n", "\n")
JWT_PUBLIC_KEY = """-----BEGIN PUBLIC KEY-----
MIICIjANBgkqhkiG9w0BAQEFAAOCAg8AMIICCgKCAgEAvEDEGKL0b+okI6QBBMiu
3GOHOG/Ml4KJ13tWyPnl5yGswf9rUGOLo0T0dXxSwxp/6g1ZeYqDR7jckuP6A3Rv
DPdKYc44eG3YB/bO2Yeq57Kx1rxvFvWZap2jTyu2wbALmmeg0ne3wkXPExTy/EQ4
LDft8nraSJuW7c+qrah+F94qKGVNvilf20V5S186iGpft2j/UAl9s81kzZKBwk7M
B+u4jSH8E3KHZVb28CVNOpnYYcLBNLsjGwZk6qbiuq1PEq4AZ5TN3EdoVP9nbIGY
BZAMwoNxP4YQN+mDRa6BU2Mhy+c9ea+fuCKRxNi3+nYjF00D28fErFFcA+BEe4A1
Hhq25PsVfUgOYvpv1F/ImPJBl8q728DEzDcj1QzL0flbPUMBV6Bsq+l2X3OdrVtQ
GXiwJfJRWIVRVDuJzdH+Te2bvuxk2d0Sq/H3uzXYd/IQU5Jw0ZZRTKs+Rzdpb8ui
eoDmq2uz6Q2WH2gPwyuVlRfatJOHCUDjd6dE93lA0ibyJmzxo/G35ns8sZoZaJrW
rVdFROm3nmAIATC/ui9Ex+tfuOkScYJ5OV1H1qXBckzRVwfOHF0IiJQP4EblLlvv
6CEL2VBz0D2+gE4K4sez6YSn3yTg9TkWGhXWCJ7vomfwIfHIdZsItqay156jMPaV
c+Ha7cw3U+n6KI4idHLiwa0CAwEAAQ==
-----END PUBLIC KEY-----"""

OPENID_JWT_ALGORITHM = "RS256"
OPENID_JWT_EXPIRE_SECONDS = 24 * 60 * 60  # 24 hours
OPENID_CODE_EXPIRE_SECONDS = 300  # 5 minutes

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

MEDIA_UPLOAD_URL = "https://i.vas3k.club/upload/multipart/"
MEDIA_UPLOAD_CODE = os.getenv("MEDIA_UPLOAD_CODE")
VIDEO_EXTENSIONS = {"mp4", "mov", "webm"}
IMAGE_EXTENSIONS = {"webp", "jpg", "jpeg", "png", "gif"}

OG_IMAGE_GENERATOR_URL = "https://scr.reliableengineer.club"
OG_IMAGE_DEFAULT = "https://reliableengineer.club/static/images/share.png"
OG_MACHINE_AUTHOR_LOGO = "https://reliableengineer.club/static/images/the_machine_logo.png"

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_BOT_URL = os.getenv("TELEGRAM_BOT_URL") or "https://t.me/vas3k_club_bot"
TELEGRAM_ADMIN_CHAT_ID = os.getenv("TELEGRAM_ADMIN_CHAT_ID")
TELEGRAM_VIBES_CHAT_ID = -1002158547445
TELEGRAM_PARLIAMENT_CHAT_ID = -1001148097898
TELEGRAM_CLUB_CHANNEL_URL = os.getenv("TELEGRAM_CLUB_CHANNEL_URL")
TELEGRAM_CLUB_CHANNEL_ID = os.getenv("TELEGRAM_CLUB_CHANNEL_ID")
TELEGRAM_CLUB_CHAT_ID = os.getenv("TELEGRAM_CLUB_CHAT_ID")
TELEGRAM_ONLINE_CHANNEL_URL = os.getenv("TELEGRAM_ONLINE_CHANNEL_URL")
TELEGRAM_ONLINE_CHANNEL_ID = os.getenv("TELEGRAM_ONLINE_CHANNEL_ID")
TELEGRAM_BOT_WEBHOOK_URL = os.getenv("TELEGRAM_BOT_WEBHOOK_URL", "https://reliableengineer.club/telegram/webhook/")
TELEGRAM_BOT_WEBHOOK_HOST = "0.0.0.0"
TELEGRAM_BOT_WEBHOOK_PORT = 8816
TELEGRAM_API_ID = os.getenv("TELEGRAM_API_ID")
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH")

WEBHOOK_SECRETS = set(filter(None, os.getenv("WEBHOOK_SECRETS", "").split(",")))

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
MAPBOX_TOKEN = os.getenv("MAPBOX_TOKEN")

DEFAULT_AVATAR = "https://i.vas3k.club/v.png"
COMMENT_EDITABLE_TIMEDELTA = timedelta(hours=48)
COMMENT_DELETABLE_TIMEDELTA = timedelta(days=10 * 365)
COMMENT_DELETABLE_BY_POST_AUTHOR_TIMEDELTA = timedelta(days=14)
RETRACT_VOTE_IN_HOURS = 24
RETRACT_VOTE_TIMEDELTA = timedelta(hours=RETRACT_VOTE_IN_HOURS)
RATE_LIMIT_POSTS_PER_DAY = 3
RATE_LIMIT_COMMENTS_PER_DAY = 100
RATE_LIMIT_COMMENT_PER_DAY_CUSTOM_KEY = "comments_per_day"
POST_VIEW_COOLDOWN_PERIOD = timedelta(days=1)  # how much time must pass before a repeat viewing of a post counts
POST_HOTNESS_PERIOD = timedelta(days=5)  # time window for hotness recalculation script
POST_DESCRIPTION_LENGTH = 250  # truncated post text length in RSS/JSON feeds and previews
MAX_COMMENTS_FOR_DELETE_VS_CLEAR = 10  # number of comments after which the post cannot be deleted
MIN_DAYS_TO_GIVE_BADGES = 50  # minimum "days" balance to buy and gift any badge
MAX_MUTE_COUNT = 25  # maximum number of users allowed to mute
CLEARED_POST_TEXT = "```\n" \
    "😥 This post was deleted by its author and only the members' comments remain. " \
    "If you'd like to adopt and develop this topic as its new author, write to the Club moderators: moderator@reliableengineer.club." \
    "\n```"


MODERATOR_USERNAME = "moderator"
DELETED_USERNAME = "deleted"

VALUES_GUIDE_URL = f"{APP_HOST}/docs/values/"
POSTING_GUIDE_URL = "https://reliableengineer.club/post/6/"
CHATS_GUIDE_URL = "https://reliableengineer.club/post/9542/"
PEOPLE_GUIDE_URL = "https://reliableengineer.club/post/2584/"

CREWS = {
    "vibes": {
        "title": "Write to the Ministry of Vibes",
        "telegram_chat_id": TELEGRAM_VIBES_CHAT_ID,
        "reasons": [
            {"code": "vibe", "text": "Sharing a vibe!"},
            {"code": "novibe", "text": "Someone's killing the vibe!"},
            {"code": "interesting", "text": "Brought you something interesting"},
            {"code": "other", "text": "Other"},
        ]
    },
    "parliament": {
        "title": "Write to the Parliament",
        "telegram_chat_id": TELEGRAM_PARLIAMENT_CHAT_ID,
        "reasons": [
            {"code": "achievement", "text": "Give or get an achievement"},
            {"code": "activity", "text": "I want to organize an activity"},
            {"code": "idea", "text": "I have an idea for the Club!"},
            {"code": "other", "text": "Just a question"},
        ]
    },
    "events": {
        "title": "Write to the Club Events organizers",
        "telegram_chat_id": -1003410014342,
    }
}


SUPPORTED_TIME_ZONES = [
	("UTC", "UTC"),
	("Asia/Almaty", "Almaty time"),
	("Europe/Amsterdam", "Amsterdam time"),
	("Europe/Belgrade", "Belgrade time"),
	("Europe/Berlin", "Berlin time"),
	("America/Argentina/Buenos_Aires", "Buenos Aires time"),
	("America/Vancouver", "Vancouver time"),
	("Europe/Warsaw", "Warsaw time"),
	("Europe/Vienna", "Vienna time"),
	("Europe/Vilnius", "Vilnius time"),
	("Asia/Vladivostok", "Vladivostok time"),
    ("Europe/Athens", "Greece time"),
	("Asia/Hong_Kong", "Hong Kong time"),
	("America/Denver", "Denver time"),
	("Asia/Dubai", "Dubai time"),
	("Europe/Dublin", "Dublin time"),
	("Asia/Yekaterinburg", "Yekaterinburg time"),
	("Asia/Yerevan", "Yerevan time"),
	("Asia/Jerusalem", "Israel time"),
	("Asia/Irkutsk", "Irkutsk time"),
	("Asia/Kamchatka", "Kamchatka time"),
	("Africa/Johannesburg", "Cape Town time"),
	("Europe/Kyiv", "Kyiv time"),
	("Europe/Chisinau", "Chisinau time"),
	("Europe/Copenhagen", "Copenhagen time"),
	("Asia/Krasnoyarsk", "Krasnoyarsk time"),
	("Asia/Kuala_Lumpur", "Kuala Lumpur time"),
	("Europe/Lisbon", "Lisbon time"),
	("Europe/London", "London time"),
	("America/Los_Angeles", "Los Angeles time"),
	("Asia/Magadan", "Magadan time"),
	("Europe/Madrid", "Madrid/Barcelona time"),
	("America/Mexico_City", "Mexico City time"),
	("Europe/Moscow", "Moscow time"),
	("Asia/Novosibirsk", "Novosibirsk time"),
	("America/New_York", "New York time"),
	("Pacific/Auckland", "Auckland time"),
	("Asia/Omsk", "Omsk time"),
	("Europe/Paris", "Paris time"),
	("Europe/Prague", "Prague time"),
	("Europe/Riga", "Riga time"),
	("Europe/Rome", "Rome time"),
	("Europe/Samara", "Samara time"),
	("America/Sao_Paulo", "São Paulo time"),
	("Asia/Seoul", "Seoul time"),
	("Australia/Sydney", "Sydney time"),
	("Asia/Singapore", "Singapore time"),
	("Europe/Istanbul", "Istanbul time"),
	("Europe/Stockholm", "Stockholm time"),
	("Asia/Bangkok", "Thailand time"),
	("Europe/Tallinn", "Tallinn time"),
	("Asia/Samarkand", "Tashkent time"),
	("Asia/Tbilisi", "Tbilisi time"),
	("Asia/Tokyo", "Tokyo time"),
	("America/Toronto", "Toronto time"),
	("Europe/Helsinki", "Helsinki time"),
	("Europe/Zurich", "Zurich time"),
	("America/Chicago", "Chicago time"),
	("Asia/Shanghai", "Shanghai time"),
	("Asia/Yakutsk", "Yakutsk time")
]


if SENTRY_DSN and not DEBUG:
    # activate sentry on production
    sentry_sdk.init(dsn=SENTRY_DSN, integrations=[
        DjangoIntegration(),
        RedisIntegration(),
    ])
    Q_CLUSTER["error_reporter"] = {
        "sentry": {
            "dsn": SENTRY_DSN
        }
    }

if DEBUG:
    INSTALLED_APPS += ["debug_toolbar"]
    MIDDLEWARE = ["debug_toolbar.middleware.DebugToolbarMiddleware"] + MIDDLEWARE

DJANGO_VITE = {
    "default": {
        "dev_mode": DEBUG and not TESTS_RUN,
        "static_url_prefix": "dist",
        "dev_server_port": int(os.getenv("VITE_DEV_SERVER_PORT", "5173")),
        "manifest_path": os.path.join(BASE_DIR, "frontend/static/dist/.vite/manifest.json"),
    }
}
