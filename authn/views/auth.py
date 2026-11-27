from datetime import datetime, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from django_q.tasks import async_task

from authn.cache import clear_auth_token_cache
from authn.decorators.auth import require_auth
from authn.models.session import Session, Code
from common.request import parse_ip_address, parse_useragent
from notifications.email.users import send_auth_email
from notifications.telegram.users import notify_user_auth
from users.models.user import User


@require_http_methods(["GET", "POST"])
def join(request):
    if request.me:
        return redirect("profile", request.me.slug)

    if request.method != "POST":
        return render(request, "auth/join.html")

    email = (request.POST.get("email") or "").strip().lower()

    try:
        validate_email(email)
    except ValidationError:
        return render(request, "error.html", {
            "title": "Плохой e-mail адрес 😣",
            "message": "Проверьте адрес почты: кажется, в нём опечатка.",
        }, status=400)

    if request.POST.get("iconsent") != "true":
        return render(request, "error.html", {
            "title": "Нужно ваше согласие 🙏",
            "message": "Отметьте согласие на обработку данных и с правилами Клуба, чтобы вступить.",
        }, status=400)

    # membership is free, so new members get the same effectively permanent membership as dev logins
    now = datetime.utcnow()
    with transaction.atomic():
        user, _ = User.objects.get_or_create(
            email=email,
            defaults=dict(
                membership_platform_type=User.MEMBERSHIP_PLATFORM_DIRECT,
                full_name=email[:email.find("@")],
                membership_started_at=now,
                membership_expires_at=now + timedelta(days=365 * 100),
                created_at=now,
                updated_at=now,
                moderation_status=User.MODERATION_STATUS_INTRO,
            ),
        )

        code = Code.create_for_user(
            user=user,
            recipient=user.email,
            length=settings.AUTH_CODE_LENGTH,
            ipaddress=parse_ip_address(request),
            useragent=parse_useragent(request),
        )

    async_task(send_auth_email, user, code)
    async_task(notify_user_auth, user, code)

    return render(request, "auth/email.html", {
        "email": user.email,
        "goto": reverse("intro"),
        "restore": user.deleted_at is not None,
    })


def login(request):
    if request.me:
        return redirect("profile", request.me.slug)

    return render(request, "auth/login.html", {
        "goto": request.GET.get("goto"),
        "email": request.GET.get("email"),
    })


@require_auth
@require_http_methods(["POST"])
def logout(request):
    token = request.COOKIES.get("token")
    Session.objects.filter(token=token).delete()
    clear_auth_token_cache(token)
    return redirect("index")
