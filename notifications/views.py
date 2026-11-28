from django.http import Http404, HttpResponse
from django.shortcuts import render, get_object_or_404

from club.exceptions import NotFound

from notifications.digests import generate_weekly_digest
from notifications.helpers import verify_notification_token
from users.models.user import User


def email_confirm(request, user_id, secret):
    user = get_object_or_404(User, id=user_id, deleted_at__isnull=True)
    if not verify_notification_token(user, secret):
        raise Http404()
    user.is_email_verified = True
    user.save(update_fields=["is_email_verified"])

    return render(request, "message.html", {
        "title": "💌 Your email address is confirmed",
        "message": "You'll now get the weekly Club journal and other notifications there."
    })


def email_unsubscribe(request, user_id, secret):
    user = get_object_or_404(User, id=user_id, deleted_at__isnull=True)
    if not verify_notification_token(user, secret):
        raise Http404()

    user.is_email_unsubscribed = True
    user.email_digest_type = User.EMAIL_DIGEST_TYPE_NOPE
    user.save(update_fields=["is_email_unsubscribed", "email_digest_type"])

    return render(request, "message.html", {
        "title": "🙅‍♀️ You've unsubscribed from all Club emails",
        "message": "We value your time, so we've unsubscribed you from everything. "
                   "You won't get any more emails from us. "
                   "If you want to subscribe again, contact support."
    })


def email_digest_switch(request, digest_type, user_id, secret):
    user = get_object_or_404(User, id=user_id, deleted_at__isnull=True)
    if not verify_notification_token(user, secret):
        raise Http404()

    if not dict(User.EMAIL_DIGEST_TYPES).get(digest_type):
        raise Http404()

    user.email_digest_type = digest_type
    user.is_email_unsubscribed = False
    user.save(update_fields=["email_digest_type", "is_email_unsubscribed"])

    if digest_type == User.EMAIL_DIGEST_TYPE_DAILY:
        return render(request, "message.html", {
            "title": "🔥 You'll now get the daily digest",
            "message": "Awesome. "
                       "Every morning you'll get your personal roundup of everything new in the Club."
        })
    elif digest_type == User.EMAIL_DIGEST_TYPE_WEEKLY:
        return render(request, "message.html", {
            "title": "📅 You'll now get only the weekly journal",
            "message": "Once a week you'll get a roundup of the week's best Club content, "
                       "plus important news, like rule changes. "
                       "It's convenient, high quality and doesn't eat your time."
        })
    elif digest_type == User.EMAIL_DIGEST_TYPE_NOPE:
        return render(request, "message.html", {
            "title": "🙅‍♀️ You've unsubscribed from Club newsletters",
            "message": "We value your time, so we've unsubscribed you from our content newsletters. "
                       "You can follow new posts on Telegram or through the bot."
        })
    else:
        return render(request, "message.html", {
            "title": "👍 Subscription settings updated",
            "message": ""
        })


def render_weekly_digest(request):
    try:
        digest, _ = generate_weekly_digest(no_footer=True)
    except NotFound:
        raise Http404()

    return HttpResponse(digest)
