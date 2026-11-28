import logging

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from django_q.tasks import async_task

from authn.decorators.auth import require_auth
from club.exceptions import AccessDenied, RateLimitException
from comments.forms import CommentForm, ReplyForm, BattleCommentForm, edit_form_class_for_comment
from comments.models import Comment
from comments.rate_limits import is_comment_rate_limit_exceeded
from common.request import parse_ip_address, parse_useragent
from notifications.telegram.comments import notify_on_comment_created
from posts.models.linked import LinkedPost
from posts.models.post import Post
from posts.models.subscriptions import PostSubscription
from posts.models.views import PostView
from search.models import SearchIndex

log = logging.getLogger(__name__)


@require_auth
def create_comment(request, post_slug):
    post = get_object_or_404(Post, slug=post_slug)
    if not post.is_commentable and not request.me.is_moderator:
        raise AccessDenied(
            title="Comments on this post are closed",
            data={"saved_text": request.POST.get("text")},
        )

    if request.POST.get("reply_to_id"):
        ProperCommentForm = ReplyForm
    elif post.type == Post.TYPE_BATTLE:
        ProperCommentForm = BattleCommentForm
    else:
        ProperCommentForm = CommentForm

    if request.method == "POST":
        form = ProperCommentForm(request.POST)
        if form.is_valid():
            if form.instance.reply_to and form.instance.reply_to.post_id != post.id:
                raise AccessDenied(title="You can't reply to a comment from another post")

            if is_comment_rate_limit_exceeded(post, request.me):
                raise RateLimitException(
                    title="🙅‍♂️ You're commenting too often",
                    message="Looks like you've hit your daily comment limit. "
                            "Time to slow down and think whether they're really worth it...",
                    data={"saved_text": request.POST.get("text")},
                )

            comment = form.save(commit=False)
            comment.post = post
            if not comment.author:
                comment.author = request.me

            comment.ipaddress = parse_ip_address(request)
            comment.useragent = parse_useragent(request)
            comment.save()

            # subscribe to top level comments
            if form.cleaned_data.get("subscribe_to_post"):
                PostSubscription.subscribe(
                    user=request.me,
                    post=post,
                    type=PostSubscription.TYPE_ALL_COMMENTS if post.author_id == request.me.id
                    else PostSubscription.TYPE_TOP_LEVEL_ONLY
                )

            # update the shitload of counters :)
            request.me.update_last_activity()
            Comment.update_post_counters(post)
            PostView.increment_unread_comments(comment)
            PostView.register_view(
                request=request,
                user=request.me,
                post=post,
            )
            SearchIndex.update_comment_index(comment)
            LinkedPost.create_links_from_text(post, comment.text)

            # send all kind of notifications
            async_task(notify_on_comment_created, comment)

            return redirect(comment.get_absolute_url())
        else:
            log.error(f"Comment form error: {form.errors}")
            return render(request, "error.html", {
                "title": "Something went wrong while posting your comment 🤷‍♂️",
                "message": f"We've been notified and will fix it soon. "
                           f"We saved your comment so you can copy it and post it again:",
                "data": {"saved_text": request.POST.get("text")}
            }, status=500)

    raise Http404()


def show_comment(request, post_slug, comment_id):
    post = get_object_or_404(Post, slug=post_slug)
    return redirect(
        reverse("show_post", kwargs={"post_type": post.type, "post_slug": post.slug}) + f"#comment-{comment_id}"
    )


@require_auth
def edit_comment(request, comment_id):
    comment = get_object_or_404(Comment.objects.select_related("post", "author"), id=comment_id)

    if not request.me.is_moderator:
        if comment.author != request.me:
            raise AccessDenied()

        if comment.is_deleted:
            raise AccessDenied(
                title="You can't edit a deleted comment",
                message="Whoever deleted it has to restore it first"
            )

        if not comment.is_editable:
            hours = int(settings.COMMENT_EDITABLE_TIMEDELTA.total_seconds() // 3600)
            raise AccessDenied(
                title="Time's up",
                message=f"A comment can only be edited within {hours} hours of posting"
            )

        if comment.post.is_draft or not comment.post.is_commentable:
            raise AccessDenied(title="Comments on this post are closed")

    post = comment.post
    FormClass = edit_form_class_for_comment(comment)

    if request.method == "POST":
        form = FormClass(request.POST, instance=comment)

        if form.is_valid():
            comment = form.save(commit=False)
            comment.is_deleted = False
            comment.html = None  # flush cache
            comment.ipaddress = parse_ip_address(request)
            comment.useragent = parse_useragent(request)
            comment.save()

            SearchIndex.update_comment_index(comment)

            return redirect("show_comment", post.slug, comment.id)
    else:
        form = FormClass(instance=comment)

    return render(request, "comments/edit.html", {
        "comment": comment,
        "post": post,
        "form": form
    })


@require_auth
@require_http_methods(["POST"])
def delete_comment(request, comment_id):
    comment = get_object_or_404(Comment.objects.select_related("post"), id=comment_id)

    if not request.me.is_moderator:
        if comment.author != request.me and request.me != comment.post.author:
            raise AccessDenied(
                title="Not allowed!",
                message="Only the comment's author, the post's author or a moderator can delete a comment"
            )

        if not comment.is_deletable_by(request.me):
            raise AccessDenied(
                title="Time's up",
                message="A comment can only be deleted in the first days after posting. "
                        "After that, only the author or a moderator can do it."
            )

        if comment.post.visibility == Post.VISIBILITY_DRAFT:
            raise AccessDenied(
                title="Post hidden!",
                message="You can't delete comments on a hidden post"
            )

    with transaction.atomic():
        comment = Comment.objects.select_related("post").select_for_update().get(id=comment_id)

        if not comment.is_deleted:
            comment.delete(deleted_by=request.me)
            was_deleted = True
        else:
            if comment.deleted_by == request.me.id or request.me.is_moderator:
                comment.undelete()
                was_deleted = False
            else:
                raise AccessDenied(
                    title="Not allowed!",
                    message="Only whoever deleted the comment can restore it"
                )

    if was_deleted:
        PostView.decrement_unread_comments(comment)
        SearchIndex.objects.filter(comment=comment).delete()
    else:
        PostView.increment_unread_comments(comment)
        SearchIndex.update_comment_index(comment)

    Comment.update_post_counters(comment.post, update_activity=False)

    return redirect("show_comment", comment.post.slug, comment.id)



@require_auth
@require_http_methods(["POST"])
def delete_comment_thread(request, comment_id):
    comment = get_object_or_404(Comment.objects.select_related("post"), id=comment_id)

    if not request.me.is_moderator:
        # only moderator can delete whole threads
        raise AccessDenied(
            title="Not allowed!",
            message="Only a moderator can delete threads"
        )

    # delete child comments completely
    Comment.objects.filter(Q(reply_to=comment) | Q(reply_to__reply_to=comment)).delete()
    Comment.objects.filter(id=comment_id).delete()

    return redirect("show_post", comment.post.type, comment.post.slug)



@require_auth
@require_http_methods(["POST"])
def pin_comment(request, comment_id):
    comment = get_object_or_404(Comment.objects.select_related("post__author", "reply_to"), id=comment_id)

    if not request.me.is_moderator and comment.post.author != request.me:
        raise AccessDenied(
            title="Not allowed!",
            message="Only the post author or a moderator can pin comments"
        )

    if comment.reply_to:
        raise AccessDenied(
            title="Not allowed!",
            message="Only top-level comments can be pinned"
        )

    comment.is_pinned = not comment.is_pinned  # toggle pin/unpin
    comment.save()

    return redirect("show_comment", comment.post.slug, comment.id)
