from django.db import transaction
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods

from authn.decorators.api import api
from club.exceptions import ApiBadRequest
from map.models import MapMessages, MapMessageVote

MIN_LATITUDE, MAX_LATITUDE = -90.0, 90.0
MIN_LONGITUDE, MAX_LONGITUDE = -180.0, 180.0


@api(require_auth=True)
@require_http_methods(["POST"])
def api_create_map_message(request):
    text = (request.POST.get("text") or "").strip()
    if not text:
        raise ApiBadRequest(title="Empty message", message="Write at least something")

    if len(text) > MapMessages.MAX_TEXT_LENGTH:
        raise ApiBadRequest(
            title="Message too long",
            message=f"Maximum length is {MapMessages.MAX_TEXT_LENGTH} characters",
        )

    try:
        latitude = float(request.POST.get("latitude"))
        longitude = float(request.POST.get("longitude"))
    except (TypeError, ValueError):
        raise ApiBadRequest(title="Unclear coordinates", message="Pick a point on the map again")

    if not MIN_LATITUDE <= latitude <= MAX_LATITUDE or not MIN_LONGITUDE <= longitude <= MAX_LONGITUDE:
        raise ApiBadRequest(title="Coordinates outside the map", message="Pick a point on the map again")

    # lock the author row so two parallel posts cannot both pass can_post()
    with transaction.atomic():
        type(request.me).objects.select_for_update().get(id=request.me.id)
        if not MapMessages.can_post(request.me):
            raise ApiBadRequest(
                title="Wait 24 hours",
                message="You can leave a message on the map once a day",
            )

        message = MapMessages.objects.create(
            author=request.me,
            text=text,
            latitude=latitude,
            longitude=longitude,
        )

    return {
        "status": "created",
        "feature": message.to_geojson_feature(request.me),
        "can_post": MapMessages.can_post(request.me),
    }


@api(require_auth=True)
@require_http_methods(["POST"])
def api_upvote_map_message(request, message_id):
    message = get_object_or_404(MapMessages, id=message_id)

    if message.author_id == request.me.id:
        raise ApiBadRequest(title="That's your message", message="You can't vote for your own messages")

    _, is_created = MapMessageVote.upvote(user=request.me, message=message, request=request)

    return {
        "upvotes": message.upvotes + (1 if is_created else 0),
        "is_voted": True,
    }
