from django.template import loader, TemplateDoesNotExist

from authn.models.session import Code
from users.moderation import UserRejectReason
from notifications.email.sender import send_transactional_email
from notifications.helpers import generate_notification_token
from users.models.user import User


def send_welcome_drink(user: User):
    welcome_drink_template = loader.get_template("notifications/emails/welcome.html")
    send_transactional_email(
        recipient=user.email,
        subject=f"Welcome drink 🍸",
        html=welcome_drink_template.render({
            "user": user,
            "secret_code": generate_notification_token(user),
        }),
        tags=["welcome"]
    )


def send_user_rejected_email(user: User, reason: UserRejectReason):
    try:
        rejected_template = loader.get_template(f"notifications/emails/rejected/{reason.value}.html")
    except TemplateDoesNotExist:
        rejected_template = loader.get_template(f"notifications/emails/rejected/intro.html")

    send_transactional_email(
        recipient=user.email,
        subject=f"😕 Not yet",
        html=rejected_template.render({"user": user}),
        tags=["rejected"]
    )


def send_auth_email(user: User, code: Code):
    auth_template = loader.get_template("notifications/emails/auth.html")
    send_transactional_email(
        recipient=user.email,
        subject=f"{code.code} is your login code",
        html=auth_template.render({"user": user, "code": code}),
        tags=["auth"]
    )


def send_unmoderated_email(user: User):
    rejected_template = loader.get_template("notifications/emails/unmoderated.html")
    send_transactional_email(
        recipient=user.email,
        subject=f"😱 You've been unmoderated",
        html=rejected_template.render({"user": user}),
        tags=["unmoderated"]
    )


def send_banned_email(user: User, days: int, reason: str):
    if not user.is_banned or not days:
        return  # not banned oO

    banned_template = loader.get_template("notifications/emails/banned.html")
    send_transactional_email(
        recipient=user.email,
        subject=f"💩 You've been banned",
        html=banned_template.render({
            "user": user,
            "days": days,
            "reason": reason,
        }),
        tags=["banned"]
    )


def send_ping_email(user: User, message: str):
    ping_template = loader.get_template("notifications/emails/ping.html")
    send_transactional_email(
        recipient=user.email,
        subject=f"👋 You've got mail",
        html=ping_template.render({"message": message}),
        tags=["ping"]
    )


def send_data_archive_ready_email(user: User, url: str):
    auth_template = loader.get_template("notifications/emails/data_archive_ready.html")
    send_transactional_email(
        recipient=user.email,
        subject=f"💽 Your data archive is ready",
        html=auth_template.render({"user": user, "url": url}),
        tags=["gdpr"]
    )


def send_delete_account_request_email(user: User, code: Code):
    auth_template = loader.get_template("notifications/emails/delete_account_request.html")
    send_transactional_email(
        recipient=user.email,
        subject=f"🧨 Account deletion code",
        html=auth_template.render({"user": user, "code": code}),
        tags=["killme"]
    )


def send_delete_account_confirm_email(user: User):
    auth_template = loader.get_template("notifications/emails/delete_account_confirm.html")
    send_transactional_email(
        recipient=user.email,
        subject=f"✌️ Your Club account will be deleted",
        html=auth_template.render({"user": user}),
        tags=["killme"]
    )
