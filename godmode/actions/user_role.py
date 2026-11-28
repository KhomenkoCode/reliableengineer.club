from django import forms
from django.shortcuts import render

from users.models.user import User
from users.utils import is_role_manageable_by_user


class UserRoleForm(forms.Form):
    role_action = forms.ChoiceField(
        label="Choose an action",
        choices=[(None, "---"), ("add", "Add role"), ("delete", "Remove role")],
        required=True,
    )

    role = forms.ChoiceField(
        label="Choose a role",
        choices=[],
        required=True,
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].choices = [(None, "---")] + [
            (role, label) for role, label in User.ROLES if is_role_manageable_by_user(role, user)
        ]


def get_role_action(request, user: User, **context):
    return render(request, "godmode/action.html", {
        **context,
        "item": user,
        "form": UserRoleForm(user=request.me),
    })


def post_role_action(request, user: User, **context):
    form = UserRoleForm(request.POST, request.FILES, user=request.me)
    if form.is_valid():
        data = form.cleaned_data

        # Roles
        if data["role"] and is_role_manageable_by_user(data["role"], request.me):
            role = data["role"]

            if data["role_action"] == "add" and role not in user.roles:
                user.roles.append(role)
                user.save()
                return render(request, "godmode/message.html", {
                    **context,
                    "title": f"{user.full_name} got the role {role}",
                    "message": f"Hooray 🎉",
                })

            if data["role_action"] == "delete" and role in user.roles:
                user.roles.remove(role)
                user.save()
                return render(request, "godmode/message.html", {
                    **context,
                    "title": f"{user.full_name} lost the role {role}",
                    "message": f"Hooray 🎉",
                })

        return render(request, "godmode/message.html", {
            **context,
            "title": f"Nothing happened...",
            "message": f"Weird",
        })
    else:
        return render(request, "godmode/action.html", {
            **context,
            "item": user,
            "form": form,
        })

