from django import forms
from django.shortcuts import render

from notifications.telegram.common import send_telegram_message, ADMIN_CHAT
from users.helpers import extend_membership
from users.models.user import User


class UserProlongForm(forms.Form):
    add_membership_days = forms.IntegerField(
        label="Add membership days",
        required=True
    )



def get_prolong_action(request, user: User, **context):
    return render(request, "godmode/action.html", {
        **context,
        "item": user,
        "form": UserProlongForm(),
    })


def post_prolong_action(request, user: User, **context):
    form = UserProlongForm(request.POST, request.FILES)
    if form.is_valid():
        data = form.cleaned_data

        # Add more days of membership
        if data["add_membership_days"] and int(data["add_membership_days"]) > 0:
            extend_membership(
                days=data["add_membership_days"],
                user=user,
            )

            send_telegram_message(
                chat=ADMIN_CHAT,
                text=f"🎁 <b>{user.slug} got {data['add_membership_days']} more days of membership</b>",
            )

        return render(request, "godmode/message.html", {
            **context,
            "title": f"{user.full_name} got {data['add_membership_days']} more days of membership",
            "message": f"Well deserved 👍",
        })
    else:
        return render(request, "godmode/action.html", {
            **context,
            "item": user,
            "form": form,
        })

