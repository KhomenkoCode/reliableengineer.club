import json
import urllib.request
import urllib.error
from datetime import datetime, timedelta

from django.db import connections
from django.conf import settings
from django.core.management import BaseCommand

from posts.models.post import Post
from users.models.user import User
from comments.models import Comment
from common.markdown.markdown import markdown_text
from utils.strings import random_string

headers = {'User-Agent': 'posts-to-dev'}

# disable foreign keys: some comment replies have an earlier created_at, which leads
# to an error, because the comment references one that isn't in the database yet.
connection = connections['default']
with connection.cursor() as cursor:
    cursor.execute('SET session_replication_role TO \'replica\';')


class Command(BaseCommand):
    help = "Import posts from the original reliableengineer.club into dev/local builds"

    def add_arguments(self, parser):
        parser.add_argument(
            "--pages",
            type=int,
            default=1,
            help="Number of feed pages to fetch",
        )

        parser.add_argument(
            "--skip",
            type=int,
            default=0,
            help="Number of pages to skip",
        )

        parser.add_argument(
            "--force",
            action="store_true",
            help="Replace posts if they already exist",
        )

        parser.add_argument(
            "--with-comments",
            action="store_true",
            help="Also parse comments (requires service_token)",
        )

        parser.add_argument(
            "--with-private",
            action="store_true",
            help="Also parse private posts (requires service_token)",
        )

        parser.add_argument(
            "--service-token",
            help="App service_token, required for private posts and comment parsing. Get one here: https://reliableengineer.club/apps/create/",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            return self.stdout.write("☢️  Only runs in DEBUG mode")

        if options["service_token"]:
            headers.update({'X-Service-Token': options["service_token"]})
            req = urllib.request.Request("https://reliableengineer.club/user/me.json", headers=headers)
            try:
                urllib.request.urlopen(req)
            except urllib.error.HTTPError:
                return self.stdout.write(" ⛔ Invalid service_token")

        if (options["with_comments"] or options["with_private"]) and not options["service_token"]:
            return self.stdout.write(
                " ⛔ The --with-comments and --with-private flags require --service-token")

        result = {
            'post_exists': 0,
            'post_created': 0,
            'post_updated': 0,
            'user_created': 0,
            'comment_created': 0,
        }

        for x in range(options['skip'], options['pages'] + options['skip']):
            url = f"https://reliableengineer.club/feed.json?page={x + 1}"
            self.stdout.write(f"📁 {url}")
            req = urllib.request.Request(url, headers=headers)
            response = urllib.request.urlopen(req)
            data = json.load(response)
            for item in data['items']:
                # skip private ones
                if not item['_club']['is_public'] and not options['with_private']:
                    continue

                author, created = create_user(item['authors'][0])
                if created:
                    result['user_created'] += 1
                    self.stdout.write(f" 👤 \"{author.full_name}\" user created")

                *_, slug, _ = item['url'].split('/')

                defaults = dict(
                    id=item['id'],
                    title=item['title'],
                    type=item['_club']['type'],
                    slug=slug,
                    text=item['content_text'],
                    html=markdown_text(item['content_text']),
                    created_at=item['date_published'],
                    last_activity_at=item['date_modified'],
                    comment_count=item['_club']['comment_count'],
                    view_count=item['_club']['view_count'],
                    upvotes=item['_club']['upvotes'],
                    is_commentable=True,
                    moderation_status=Post.MODERATION_APPROVED,
                    is_public=item['_club']['is_public'],
                    author_id=author.id,
                    published_at=item['date_published'],
                    coauthors=[]
                )

                if item['_club']['type'] == "project":
                    defaults['image'] = author.avatar,  # hack for posts of type "project", so we don't hit vas3k unnecessarily

                try:
                    post = Post.objects.get(id=item['id'])
                    if not options['force']:
                        result['post_exists'] += 1
                        self.stdout.write(f" 📌 \"{item['title']}\" already exists")
                        continue
                    else:
                        post.__dict__.update(**defaults)
                        post.save()
                        result['post_updated'] += 1
                        self.stdout.write(f" 📝 \"{item['title']}\" updated")

                except Post.DoesNotExist:
                    post = Post.objects.create(**defaults)
                    post.last_activity_at=item['date_modified']
                    post.save()
                    result['post_created'] += 1
                    self.stdout.write(f" 📄 \"{item['title']}\" created")

                if options['with_comments']:
                    comments = parse_comments(item['id'], item['url'])
                    result['comment_created'] += comments
                    self.stdout.write(f"  💬 for post \"{item['title']}\" parsed {comments} comments")

        self.stdout.write("")
        self.stdout.write("Done 🌮")
        self.stdout.write(f"📄 New posts: {result['post_created']}")
        self.stdout.write(f"📌 Already existed: {result['post_exists']}")
        self.stdout.write(f"📝 Updated: {result['post_updated']}")
        self.stdout.write(f"👤 New users: {result['user_created']}")
        self.stdout.write(f"💬 New comments: {result['comment_created']}")


def create_user(author):

    if 'name' in author:
        name = author['name']
    else:
        name = author['full_name']

    defaults = dict(
        avatar=author['avatar'],
        email=random_string(30),
        full_name=name,
        company="FAANG",
        position="Team Lead, of course",
        balance=10000,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
        membership_started_at=datetime.utcnow(),
        membership_expires_at=datetime.utcnow() + timedelta(days=365 * 100),
        is_email_verified=True,
        moderation_status=User.MODERATION_STATUS_APPROVED,
        roles=[],
    )
    if 'id' not in author:
        *_, slug, _ = author['url'].split('/')
        defaults.update(slug=slug)

        if 'X-Service-Token' in headers.keys():
            req = urllib.request.Request(f"https://reliableengineer.club/user/{slug}.json", headers=headers)
            response = urllib.request.urlopen(req)
            data = json.load(response)
            defaults.update(**data['user'])
    else:
        defaults.update(**author)

    if 'is_active_member' in defaults.keys():
        defaults.pop('is_active_member')

    if 'payment_status' in defaults.keys():
        defaults.pop('payment_status')

    return User.objects.get_or_create(slug=defaults['slug'], defaults=defaults)


def parse_comments(post_id, url):
    req = urllib.request.Request(f"{url}comments.json", headers=headers)
    response = urllib.request.urlopen(req)
    data = json.load(response)
    comments = []
    for comment in data['comments']:
        if not Comment.objects.filter(id=comment['id']).exists():
            create_user(comment['author'])

            comments.append(Comment(
                id=comment['id'],
                text=comment['text'],
                author_id=comment['author']['id'],
                reply_to_id=comment['reply_to_id'],
                created_at=comment['created_at'],
                upvotes=comment['upvotes'],
                post_id=post_id,
            ))

    Comment.objects.bulk_create(comments, 100)
    return len(comments)
