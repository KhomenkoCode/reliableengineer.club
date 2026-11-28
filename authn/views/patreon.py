from urllib.parse import urlencode

from django.conf import settings
from django.shortcuts import render, redirect
from django.utils.html import escape
from django.utils.safestring import mark_safe

from authn.decorators.auth import require_auth
from authn.exceptions import PatreonException
from authn.providers import patreon
from club import features
from common.feature_flags import require_feature
from users.models.user import User


@require_auth
@require_feature(features.PATREON_AUTH_ENABLED)
def patreon_sync(request):
    query_string = urlencode(
        {
            "response_type": "code",
            "client_id": settings.PATREON_CLIENT_ID,
            "redirect_uri": settings.PATREON_REDIRECT_URL,
            "scope": settings.PATREON_SCOPE,
        }
    )
    return redirect(f"{settings.PATREON_AUTH_URL}?{query_string}")


@require_auth
@require_feature(features.PATREON_AUTH_ENABLED)
def patreon_sync_callback(request):
    code = request.GET.get("code")
    if not code:
        return render(request, "error.html", {
            "title": "Something broke between us and Patreon",
            "message": "It happens. Try logging in again"
        }, status=500)

    try:
        auth_data = patreon.fetch_auth_data(code)
        user_data = patreon.fetch_user_data(auth_data["access_token"])
    except PatreonException as ex:
        if "invalid_grant" in str(ex):
            return render(request, "error.html", {
                "title": "Here's the thing 😭",
                "message": "Patreon's authorization is crap. "
                           "It doesn't immediately notice that you've become a patron and returns "
                           "a “declined” status for the first few minutes, sometimes hours. "
                           "I've already contacted their support, but for now you need to wait a bit and log in again. "
                           "If it keeps refusing, message me on Patreon."
            }, status=503)

        return render(request, "error.html", {
            "message": "Couldn't load your profile from Patreon's servers. "
                       "Try again, it'll probably fix itself. "
                       f"If not, here's the error text you can send me:",
            "data": str(ex)
        }, status=504)

    membership = patreon.parse_active_membership(user_data)
    if not membership:
        return render(request, "error.html", {
            "title": "You need to be a patron to be in the Club",
            "message": mark_safe(
                       "Looks like you're not a patron of <a href=\"https://www.patreon.com/join/vas3k\">@vas3k</a>. "
                       "And that's one of the main requirements for joining the Club.<br><br>"
                       "Sometimes your bank also declines Patreon's charges. "
                       "Check that everything is fine there."
                       )
        }, status=402)

    if membership.email and request.me.email.lower() != membership.email.lower():
        # user and patreon emails do not match
        return render(request, "error.html", {
            "title": "⛔️ Your email doesn't match your Patreon email",
            "message": mark_safe(
                       f"To extend your account, your Club and Patreon email addresses must match.<br><br> "
                       f"Right now it's {escape(membership.email)} there and {escape(request.me.email)} here.<br><br> "
                       "That's not allowed, since it would let several people extend with one subscription :)"
                       )
        }, status=400)

    if request.me.membership_platform_type != User.MEMBERSHIP_PLATFORM_PATREON:
        # wrong platform
        return render(request, "error.html", {
            "title": "⛔️ You're not a legacy user",
            "message": "Patreon is an old login method. It's kept only for old-timers "
                       "who subscribed years ago and don't want to move anywhere. "
                       "According to our records, you've already switched to a better payment method and can't go back."
        }, status=400)

    if request.me.patreon_id != membership.user_id:
        # wrong patreon id
        return render(request, "error.html", {
            "title": "⛔️ This doesn't seem to be your Patreon",
            "message": "Your Patreon ID doesn't match the one we have on record. "
                       "You're probably using the wrong account."
        }, status=400)

    # update membership dates
    if membership.expires_at > request.me.membership_expires_at:
        request.me.membership_expires_at = membership.expires_at
    request.me.save()

    return redirect("profile", request.me.slug)
