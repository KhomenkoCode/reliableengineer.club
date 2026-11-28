from datetime import datetime, timedelta

from django import forms
from django.conf import settings
from django.shortcuts import render

from authn.cache import clear_auth_token_cache_for_user
from authn.models.session import Session
from notifications.email.users import send_delete_account_confirm_email
from notifications.telegram.common import send_telegram_message, ADMIN_CHAT
from rooms.helpers import ban_user_in_all_chats
from users.models.user import User


class UserDeleteForm(forms.Form):
    delete_account = forms.BooleanField(
        label="Delete the account and reset membership",
        initial=True,
        required=True
    )
    ban_in_chats = forms.BooleanField(
        label="Ban in all chats",
        initial=True,
        required=False
    )


def get_delete_action(request, user: User, **context):
    return render(request, "godmode/action.html", {
        **context,
        "item": user,
        "form": UserDeleteForm(),
    })


def post_delete_action(request, user: User, **context):
    form = UserDeleteForm(request.POST, request.FILES)
    if form.is_valid():
        data = form.cleaned_data

        # Delete account
        if data["delete_account"] and request.me.is_god:
            user.membership_expires_at = datetime.utcnow()
            user.is_banned_until = datetime.utcnow() + timedelta(days=9999)
            user.metadata = {
                **(user.metadata or {}),
                "last_ban": {
                    "days": 9999,
                    "reason": "User deleted",
                }
            }
            user.save()

            # mark user for deletion
            user.deleted_at = datetime.utcnow()
            user.save()

            # remove sessions
            clear_auth_token_cache_for_user(user)
            Session.objects.filter(user=user).delete()

            # notify user
            send_delete_account_confirm_email(
                user=user,
            )

            # notify admins
            send_telegram_message(
                chat=ADMIN_CHAT,
                text=f"💀 User deleted by admins: {settings.APP_HOST}/user/{user.slug}/",
            )

        if data["ban_in_chats"] and user.telegram_id and request.me.is_god:
            ban_user_in_all_chats(
                user=user,
                is_permanent=True,
            )

        return render(request, "godmode/message.html", {
            **context,
            "title": f"{user.full_name} was deleted",
            "message": f"They'll get a message by email and Telegram, and all their data will be deleted in 3 days.",
        })
    else:
        return render(request, "godmode/action.html", {
            **context,
            "item": user,
            "form": form,
        })

