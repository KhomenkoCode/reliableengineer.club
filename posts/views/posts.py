from urllib.parse import urlsplit

from django.conf import settings
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from django_q.tasks import async_task

from authn.helpers import check_user_permissions
from authn.decorators.auth import require_auth
from club.exceptions import AccessDenied, ContentDuplicated, RateLimitException
from notifications.telegram.posts import send_published_post_to_moderators, notify_author_friends, \
    announce_in_online_channel, send_intro_changes_to_moderators, notify_post_label_changed, \
    notify_post_coauthors_changed
from posts.forms.compose import POST_TYPE_MAP, PostTextForm
from posts.helpers import MARKDOWN_IMAGES_RE
from posts.models.linked import LinkedPost
from posts.models.post import Post
from posts.models.subscriptions import PostSubscription
from posts.models.views import PostView
from posts.renderers import render_post
from search.models import SearchIndex


def show_post(request, post_type, post_slug):
    post = get_object_or_404(Post, slug=post_slug)

    # post_type can be changed by moderator
    if post.type != post_type:
        return redirect("show_post", post.type, post.slug)

    # drafts are visible only to authors, coauthors and moderators
    if not post.can_view(request.me):
        raise Http404()

    # don't show private posts into public
    if not post.is_public:
        access_denied = check_user_permissions(request, post=post)
        if access_denied:
            return access_denied

    # record a new view
    last_view_at = None
    if request.me:
        request.me.update_last_activity()
        post_view, last_view_at = PostView.register_view(
            request=request,
            user=request.me,
            post=post,
        )
    else:
        PostView.register_anonymous_view(
            request=request,
            post=post,
        )

    # find linked posts and sort them by upvotes
    linked_posts = sorted({
        link.post_to if link.post_to != post else link.post_from
        for link in LinkedPost.links_for_post(post)[:50]
    }, key=lambda p: p.upvotes, reverse=True)

    # force cleanup deleted/hidden posts from linked
    linked_posts = [p for p in linked_posts if not p.is_draft]

    return render_post(request, post, {
        "post_last_view_at": last_view_at,
        "linked_posts": linked_posts,
    })


@require_safe
@never_cache
def show_post_og(request, post_type, post_slug):
    post = get_object_or_404(
        Post.objects.select_related("author", "room").exclude(visibility=Post.VISIBILITY_DRAFT),
        slug=post_slug,
        deleted_at__isnull=True,
    )

    images = MARKDOWN_IMAGES_RE.findall(post.text)
    if post.image and post.type != Post.TYPE_LINK:
        images.insert(0, post.image)

    image = next((
        url for url in images
        if urlsplit(url).path.rsplit(".", 1)[-1].lower() in {"jpg", "jpeg", "png", "webp"}
    ), None)

    return render(request, "posts/og.html", {
        "post": post,
        "background_url": request.build_absolute_uri(image) if image else None,
    })


@require_auth
def unpublish_post(request, post_slug):
    if request.method != "POST":
        return render(request, "confirm.html", {
            "title": f"Move the post to drafts?",
            "message": "The post won't be visible in the feed anymore, but it will stay in your drafts",
            "button": "Yes, to drafts!"
        })

    post = get_object_or_404(Post, slug=post_slug)
    if not request.me.is_moderator:
        if post.author != request.me:
            raise AccessDenied(title="Only the author or a moderator can delete the post")

        if not post.is_safely_deletable_by_author:
            raise AccessDenied(
                title="Only a moderator can fully delete this post",
                message=f"Because it already has more than {settings.MAX_COMMENTS_FOR_DELETE_VS_CLEAR} comments "
                        f"and some of them may be valuable to their authors and the community as a whole"
            )

    post.unpublish()

    return redirect("show_post", post.type, post.slug)


@require_auth
def clear_post(request, post_slug):
    if request.method != "POST":
        return render(request, "confirm.html", {
            "title": f"Clear the post?",
            "message": "The post's content will be deleted and the author anonymized. "
                       "Only the title and the comments will remain",
            "button": "Clear it!"
        })

    post = get_object_or_404(Post, slug=post_slug)
    if post.author != request.me and not request.me.is_moderator:
        raise AccessDenied(title="Only the author or a moderator can clear the post")

    post.clear()

    return redirect("show_post", post.type, post.slug)


@require_auth
def delete_post(request, post_slug):
    post = get_object_or_404(Post, slug=post_slug)
    if post.author != request.me:
        raise AccessDenied()

    if post.deleted_at:
        # restore post
        if request.method != "POST":
            return render(request, "confirm.html", {
                "title": f"Restore the post?",
                "message": "It will reappear in your drafts",
                "button": "Yes, restore"
            })

        post.undelete()
    else:
        # delete post
        if request.method != "POST":
            return render(request, "confirm.html", {
                "title": f"Delete the post?",
                "message": "It will disappear from the main page and your drafts",
                "button": "Yes, delete"
            })

        post.delete()

    return redirect("compose")


@require_auth
def compose(request):
    drafts = Post.objects\
        .filter(visibility=Post.VISIBILITY_DRAFT, deleted_at__isnull=True)\
        .filter(Q(author=request.me) | Q(coauthors__contains=[request.me.slug]))[:100]

    return render(request, "posts/compose/compose.html", {
        "drafts": drafts
    })


@require_auth
def compose_type(request, post_type):
    if post_type not in dict(Post.TYPES):
        raise Http404()

    return create_or_edit(request, post_type, mode="create")


@require_auth
def edit_post(request, post_slug):
    post = get_object_or_404(Post, slug=post_slug)
    if not post.can_edit(request.me):
        raise AccessDenied()

    return create_or_edit(request, post.type, post=post, mode="edit")


def create_or_edit(request, post_type, post=None, mode="create"):
    FormClass = POST_TYPE_MAP.get(post_type) or PostTextForm

    if post_type == Post.TYPE_DOCS and not request.me.is_god:
        raise AccessDenied("You can't create or edit docs :(")

    # show blank form on GET
    if request.method != "POST":
        form = FormClass(instance=post)
        return render(request, f"posts/compose/{post_type}.html", {
            "mode": mode,
            "post_type": post_type,
            "form": form,
        })

    # validate form on POST
    form = FormClass(request.POST, request.FILES, instance=post)
    if form.is_valid():
        if (post and post.type != Post.TYPE_INTRO) and not request.me.is_moderator:
            if Post.check_duplicate(
                user=request.me,
                title=form.cleaned_data["title"],
                ignore_post_id=post.id if post else None
            ):
                raise ContentDuplicated()

            is_ok = Post.check_rate_limits(request.me)
            if not is_ok:
                raise RateLimitException(
                    title="🙅‍♂️ Too many posts",
                    message="You've created too many posts lately. Please be patient."
                )

        post = form.save(commit=False)
        if not post.author_id:
            post.author = request.me
        post.type = post_type
        post.html = None  # flush cache
        post.save()

        # create new post
        if mode == "create" or post.is_draft:
            PostSubscription.subscribe(request.me, post, type=PostSubscription.TYPE_ALL_COMMENTS)

        # publish post for the first time
        action = request.POST.get("action")
        if action == "publish":
            post.publish()

            async_task(send_published_post_to_moderators, post=post)
            async_task(notify_author_friends, post=post)
            async_task(announce_in_online_channel, post=post)

        # update post and room stats
        if post.visibility != Post.VISIBILITY_DRAFT:
            if post.room:
                post.room.update_last_activity()

            SearchIndex.update_post_index(post)
            LinkedPost.create_links_from_text(post, post.text)

        # track label and coauthors changes
        if "label_code" in form.changed_data:
            async_task(notify_post_label_changed, post)

        if "coauthors" in form.changed_data:
            async_task(notify_post_coauthors_changed, post)

        # track intro changes
        if post.type == Post.TYPE_INTRO and not post.is_draft:
            async_task(send_intro_changes_to_moderators, post=post)

        return redirect("show_post", post.type, post.slug)

    return render(request, f"posts/compose/{post_type}.html", {
        "mode": mode,
        "post_type": post_type,
        "form": form,
    })
