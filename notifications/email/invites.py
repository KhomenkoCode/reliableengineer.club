from django.template import loader

from notifications.email.sender import send_transactional_email
from users.models.user import User


def send_invited_email(from_user: User, to_user: User):
    invite_template = loader.get_template("notifications/emails/invited.html")
    send_transactional_email(
        recipient=to_user.email,
        subject=f"🚀 You've been invited to the Club",
        html=invite_template.render({"from_user": from_user, "to_user": to_user}),
        tags=["invited"]
    )


def send_account_renewed_email(from_user: User, to_user: User):
    invite_template = loader.get_template("notifications/emails/invite_renewed.html")
    send_transactional_email(
        recipient=to_user.email,
        subject=f"🚀 Your Club account has been extended",
        html=invite_template.render({"from_user": from_user, "to_user": to_user}),
        tags=["invited"]
    )
