from django import forms
from django.shortcuts import render

from common.data.hats import HATS
from common.forms import ImageUploadField
from users.models.user import User


class UserHatForm(forms.Form):
    add_hat = forms.BooleanField(label="Give a new hat", required=False)

    new_hat = forms.ChoiceField(
        label="Pick an existing one",
        choices=[(None, "---")] + [(key, value.get("title")) for key, value in HATS.items()],
        required=False,
    )

    new_hat_name = forms.CharField(
        label="Create a new title",
        max_length=48,
        required=False
    )

    new_hat_icon = ImageUploadField(
        label="Icon",
        required=False,
        resize=(256, 256),
    )

    new_hat_color = forms.CharField(
        label="Color",
        initial="#000000",
        max_length=16,
        required=False
    )

    remove_hat = forms.BooleanField(
        label="Remove the current hat",
        required=False
    )


def get_hat_action(request, user: User, **context):
    return render(request, "godmode/action.html", {
        **context,
        "item": user,
        "form": UserHatForm(),
    })


def post_hat_action(request, user: User, **context):
    form = UserHatForm(request.POST, request.FILES)
    if form.is_valid():
        data = form.cleaned_data

        # Hats
        if data["remove_hat"]:
            user.hat = None
            user.save()

            return render(request, "godmode/message.html", {
                **context,
                "title": f"{user.full_name}'s hat was taken away",
                "message": f"Oh well...",
            })

        if data["add_hat"]:
            if data["new_hat"]:
                hat = HATS.get(data["new_hat"])
                if hat:
                    user.hat = {"code": data["new_hat"], **hat}
                    user.save()
            else:
                user.hat = {
                    "code": "custom",
                    "title": data["new_hat_name"],
                    "icon": data["new_hat_icon"],
                    "color": data["new_hat_color"],
                }
                user.save()

        return render(request, "godmode/message.html", {
            **context,
            "title": f"{user.full_name} got the hat {user.hat.get('title', 'untitled')}",
            "message": f"Hooray 🎉",
        })
    else:
        return render(request, "godmode/action.html", {
            **context,
            "item": user,
            "form": form,
        })

