from datetime import datetime

from zoneinfo import ZoneInfo
from django import forms
from django.conf import settings
from django.contrib.postgres.forms import SimpleArrayField
from django.core.exceptions import ValidationError
from django.core.validators import MinLengthValidator
from gunicorn.config import PostRequest
from slugify import slugify_filename

from common.regexp import EMOJI_RE
from common.url_metadata_parser import parse_url_preview
from posts.models.post import Post
from common.forms import ImageUploadField
from rooms.models import Room
from tags.models import Tag
from users.models.user import User


class CollectibleTagField(forms.CharField):
    widget = forms.TextInput(attrs={
        "minlength": 5,
        "maxlength": 32,
        "title": "A tag must start with an emoji, then a space, then a name of up to 32 characters"
    })

    def prepare_value(self, value):
        if value:
            tag = Tag.objects.filter(code=value).first()
            if tag:
                return tag.name
        return value

    def to_python(self, value):
        if not value:
            return None

        if " " not in value:
            raise ValidationError("A tag must start with an emoji, followed by a space and then a name")

        tag_emoji, tag_text = value.split(" ", 1)
        if not EMOJI_RE.match(tag_emoji):
            raise ValidationError("A tag must start with an emoji")

        if not tag_text:
            raise ValidationError("The tag name can't be empty")

        tag_code = slugify_filename(value).lower()
        if not tag_code:
            return None

        tag, _ = Tag.objects.get_or_create(
            code=tag_code,
            defaults=dict(
                name=value,
                group=Tag.GROUP_COLLECTIBLE,
            )
        )
        return tag.code


class AbstractPostForm(forms.ModelForm):
    room = forms.ModelChoiceField(
        label="Room",
        required=False,
        blank=True,
        queryset=Room.visible_rooms().order_by("title"),
    )
    collectible_tag_code = CollectibleTagField(
        label="Attach a collectible tag",
        max_length=32,
        required=False,
    )
    is_room_only = forms.BooleanField(
        label="Post only for this room (not shown on the main page)",
        initial=False,
        required=False
    )
    is_public = forms.ChoiceField(
        label="Visible to the outside internet?",
        choices=((True, "Public post"), (False, "Members only")),
        widget=forms.RadioSelect(attrs={"required": "required"}),
        required=False
    )

    class Meta:
        abstract = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if "coauthors" in self.fields and self.instance.author_id:
            self.initial["coauthors"] = [
                slug for slug in self.initial.get("coauthors", []) if slug != self.instance.author.slug
            ]

    def clean_coauthors(self):
        coauthors = self.cleaned_data.get("coauthors")
        if not coauthors:
            return []
        coauthors = [coauthor.replace("@", "", 1) for coauthor in coauthors]

        if self.instance.author_id:
            coauthors = [coauthor for coauthor in coauthors if coauthor != self.instance.author.slug]

        seen = set()
        duplicated_coauthors = [coauthor for coauthor in coauthors if coauthor in seen or seen.add(coauthor)]
        if duplicated_coauthors:
            raise ValidationError("Users are already co-authors: {}".format(', '.join(duplicated_coauthors)))

        non_existing_coauthors = [coauthor for coauthor in coauthors if not User.objects.filter(slug=coauthor).exists()]
        if non_existing_coauthors:
            raise ValidationError("Users don't exist: {}".format(', '.join(non_existing_coauthors)))

        return coauthors

    def clean_is_room_only(self):
        new_value = self.cleaned_data.get("is_room_only")

        if new_value is None:
            return self.instance.is_room_only

        # already moderated posts cannot change "room-only" setting
        if self.instance.moderation_status in [Post.MODERATION_APPROVED, Post.MODERATION_FORGIVEN]:
            if new_value and self.instance.is_room_only:
                raise ValidationError("Posts can't be moved back out of rooms. Only a moderator can do that")

        return new_value


class IntroForm(forms.ModelForm):
    text = forms.CharField(
        label="Intro text",
        required=True,
        max_length=500000,
        min_length=600,
        widget=forms.Textarea(
            attrs={
                "minlength": 600,
                "maxlength": 500000,
                "class": "markdown-editor-full",
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "text",
        ]


class PostTextForm(AbstractPostForm):
    title = forms.CharField(
        label="Title",
        required=True,
        max_length=128,
        widget=forms.TextInput(attrs={"placeholder": "Title 🤙"}),
    )
    text = forms.CharField(
        label="Post text",
        required=True,
        max_length=500000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
                "placeholder": "Dear Martin…"
            }
        ),
    )
    coauthors = SimpleArrayField(
        forms.CharField(max_length=32),
        max_length=10,
        label="Post co-authors",
        required=False,
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "room",
            "coauthors",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]


class PostLinkForm(AbstractPostForm):
    url = forms.URLField(
        label="Link",
        required=True,
        widget=forms.TextInput(attrs={"placeholder": "Paste the link here 🤏"}),
    )
    title = forms.CharField(
        label="Title",
        required=True,
        max_length=128,
        widget=forms.TextInput(attrs={"placeholder": "Link title"}),
    )
    text = forms.CharField(
        label="TL;DR",
        required=True,
        max_length=50000,
        widget=forms.Textarea(
            attrs={
                "minlength": 350,
                "maxlength": 50000,
                "class": "markdown-editor-full",
                "data-listen": "keyup",
                "placeholder": "Write a TL;DR to save others time."
                               "\n\nBriefly say what the link is about, list the key points "
                               "that caught your attention and why each of us should go read it."
                               "\n\nIf the topic invites discussion, ask a couple of questions of your own.",
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "url",
            "room",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]

    def clean(self):
        cleaned_data = super().clean()

        parsed_url = parse_url_preview(cleaned_data.get("url"))
        if parsed_url:
            self.instance.metadata = {
                **(self.instance.metadata or {}),
                **dict(parsed_url._asdict())
            }
            self.instance.url = parsed_url.url
            self.instance.image = parsed_url.favicon

        return cleaned_data


class PostQuestionForm(AbstractPostForm):
    title = forms.CharField(
        label="Title",
        required=True,
        max_length=128,
        widget=forms.TextInput(attrs={"placeholder": "Your question, short and clear 🤔"}),
    )
    text = forms.CharField(
        label="Detailed version",
        required=True,
        max_length=500000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
                "placeholder": "The more details, the sooner someone can help you. "
                               "But don't overdo it. "
                               "\n\nIt's especially useful to know which solutions "
                               "you've already tried and why they didn't work.",
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "room",
            "collectible_tag_code",
            "is_room_only",
            "is_public"
        ]


class PostRequestForm(AbstractPostForm):
    title = forms.CharField(
        label="I want a post:",
        required=True,
        max_length=128,
        widget=forms.TextInput(attrs={"placeholder": "how to get a relocation visa without losing your mind"}),
    )
    text = forms.CharField(
        label="Tell us more about what you'd like to read in the post, "
               "which questions you want answered and what personal experience interests you 👇",
        required=True,
        max_length=5000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 5000,
                "class": "markdown-editor-full",
                "placeholder": "So the author doesn't have to ask you in the comments "
                               "“what exactly would you like to know?”, "
                               "describe all your questions here..."
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "is_public",
        ]


class PostEventForm(AbstractPostForm):
    def __init__(self, *args, **kwargs):
        instance = kwargs.get("instance")
        if instance and instance.metadata:
            kwargs.update(initial={
                "event_day": instance.metadata.get("event", {}).get("day") or datetime.utcnow().day,
                "event_month": instance.metadata.get("event", {}).get("month") or datetime.utcnow().month,
                "event_time": instance.metadata.get("event", {}).get("time") or "00:00",
                "event_timezone": instance.metadata.get("event", {}).get("timezone") or "UTC",
                "event_location": instance.metadata.get("event", {}).get("location") or "",
            })
        super().__init__(*args, **kwargs)

    title = forms.CharField(
        label="Event name",
        required=True,
        max_length=128,
        widget=forms.TextInput(attrs={"placeholder": "Event name and date 📅"}),
    )
    event_day = forms.ChoiceField(
        label="Day",
        required=True,
        initial=lambda: datetime.utcnow().day,
        choices=[(i, i) for i in range(1, 32)],
    )
    event_month = forms.ChoiceField(
        label="Month",
        required=True,
        initial=lambda: datetime.utcnow().month,
        choices=[
            (1, "January"),
            (2, "February"),
            (3, "March"),
            (4, "April"),
            (5, "May"),
            (6, "June"),
            (7, "July"),
            (8, "August"),
            (9, "September"),
            (10, "October"),
            (11, "November"),
            (12, "December"),
        ]
    )
    event_time = forms.TimeField(
        label="Time",
        required=True,
        widget=forms.TimeInput(attrs={"type": "time", "value": "10:00"}),
    )
    event_timezone = forms.ChoiceField(
        label="Time zone",
        required=True,
        choices=settings.SUPPORTED_TIME_ZONES
    )
    event_location = forms.CharField(
        label="Location",
        required=True,
        max_length=140,
        widget=forms.TextInput(attrs={"placeholder": "📍 Address or link"}),
    )
    text = forms.CharField(
        label="Detailed description",
        required=True,
        max_length=500000,
        initial="Briefly describe the event and why people should come: "
                "the format and planned activities. "
                "If it's part of a series, link to the previous one or tell us how it went.\n\n"
                "# Who it's for\n\n"
                "If the event has a theme (for example, a film club or a hackathon), "
                "explain the minimum entry level or how to prepare.\n"
                "Inviting people to a bar? Tell us what it's known for and what's on the menu.\n\n"
                "# Registration\n\n"
                "If registration is required, explain how, for example, "
                "fill in a form or sign up in the comments.\n\n"
                "# Where and when\n\n"
                "When people should arrive and roughly when the event ends. "
                "How to find the entrance: add a map link or draw the route.\n\n"
                "# Restrictions\n\n"
                "Is capacity limited? No dogs allowed? No alcohol?\n"
                "# Contacts\n\n"
                "Organizer contacts or a chat "
                "where people can send questions and discuss the plans.",
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
            }
        ),
    )
    coauthors = SimpleArrayField(
        forms.CharField(max_length=32),
        max_length=10,
        label="Post co-authors",
        required=False,
    )


    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "room",
            "coauthors",
            "collectible_tag_code",
            "is_room_only",
            "is_public"
        ]

    def clean(self):
        cleaned_data = super().clean()

        # validate event date
        try:
            now = datetime.utcnow()
            year = now.year if int(cleaned_data["event_month"]) >= now.year else now.year + 1
            datetime(
                year=year,
                month=int(cleaned_data["event_month"]),
                day=int(cleaned_data["event_day"]),
                hour=cleaned_data["event_time"].hour,
                minute=cleaned_data["event_time"].minute,
                second=cleaned_data["event_time"].second,
            )
        except (KeyError, ValueError):
            raise ValidationError({"event_day": "This date doesn't exist"})

        self.instance.metadata = {
            **(self.instance.metadata or {}),
            **{
                "event": {
                    "day": cleaned_data["event_day"],
                    "month": cleaned_data["event_month"],
                    "time": str(cleaned_data["event_time"]),
                    "timezone": cleaned_data["event_timezone"],
                    "utc_offset": datetime.now(ZoneInfo(cleaned_data["event_timezone"]))
                    .utcoffset().total_seconds() // 60,
                    "location": cleaned_data["event_location"],
                    "participants": self.instance.metadata.get("event", {}).get("participants", []) \
                        if self.instance and self.instance.metadata else [],
                }
            }
        }
        return cleaned_data


class PostProjectForm(AbstractPostForm):
    title = forms.CharField(
        label="Project name",
        required=True,
        max_length=128,
        widget=forms.TextInput(attrs={"placeholder": "Project name and what it's about 🏗"}),
    )
    url = forms.URLField(
        label="Link to the project page 👇",
        required=True,
        widget=forms.TextInput(attrs={"placeholder": "https://"}),
    )
    image = ImageUploadField(
        label="Screenshot or icon",
        required=True,
        resize=(1024, 1024),
    )
    text = forms.CharField(
        label="Description",
        required=True,
        initial="🤗 Tell us all the insider details about your project.\n\n "
                "Below is a list of popular questions people usually want answered. "
                "It's here to help you past the blank page and give you a basic structure. "
                "Don't take it literally. What matters is that your experience is useful for others to read.\n\n"
                "⚠️ Once again: short one-word answers don't count as a good project story "
                "and moderators will treat them as spam. We're interested in your experience and stories, "
                "not technical answers to questions!\n\n"
                "### Tell us about yourself and the project\n\n\n\n"
                "### How did the idea come about? What inspired you?\n\n\n\n"
                "### What went into the prototype and how long did it take?\n\n\n\n"
                "### What tech stack did you use? Why?\n\n\n\n"
                "### How did you launch and find your first users?\n\n\n\n"
                "### What were the most unexpected difficulties?\n\n\n\n"
                "### How much did you spend and earn? Any ideas on how to monetize it?\n\n\n\n"
                "### What are your plans for the future?\n\n\n\n"
                "### Do you need any advice or help from the Club?\n\n\n\n"
                "### What advice would you give to those following in your footsteps?\n\n",
        max_length=500000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
                "data-listen": "keyup",
                "placeholder": "Tell us the details of your project!"
                               "\n- What is it and how does it help people?"
                               "\n- How did the idea come about?"
                               "\n- What tech stack did you use?"
                               "\n- What were the most unexpected difficulties?"
                               "\n- How much did you spend and earn in the end?"
                               "\n- Do you need any advice or help from the Club?"
            }
        ),
    )
    coauthors = SimpleArrayField(
        forms.CharField(max_length=32),
        max_length=10,
        label="Post co-authors",
        required=False,
    )

    def clean_text(self):
        text = self.cleaned_data["text"]

        if self.data.get("action") == "publish" or not self.instance.is_draft:
            MinLengthValidator(1500)(text)

        return text

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "room",
            "url",
            "image",
            "coauthors",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]


class PostBattleForm(AbstractPostForm):
    def __init__(self, *args, **kwargs):
        instance = kwargs.get("instance")
        if instance and instance.metadata:
            kwargs.update(initial={
                "side_a": instance.metadata.get("battle", {}).get("sides", {}).get("a", {}).get("name") or "",
                "side_b": instance.metadata.get("battle", {}).get("sides", {}).get("b", {}).get("name") or "",
            })
        super().__init__(*args, **kwargs)

    side_a = forms.CharField(
        label="One side",
        required=True,
        max_length=64,
    )
    side_b = forms.CharField(
        label="Other side",
        required=True,
        max_length=64,
    )
    text = forms.CharField(
        label="Context",
        required=True,
        max_length=500000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 5000,
                "class": "markdown-editor-full",
                "placeholder": "Not every dilemma is obvious at first glance. "
                               "Give us a bit of context.\n\n"
                               "Try not to give subjective opinions. "
                               "Your opinion could sway participants and skew the results. "
                               "Better post it as the first comment after the battle is published.",
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "text",
            "room",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]

    def clean(self):
        cleaned_data = super().clean()
        self.instance.is_public = True  # FIXME: dirty hardcode
        self.instance.metadata = {
            "battle": {
                "sides": {
                    "a": {"name": cleaned_data["side_a"]},
                    "b": {"name": cleaned_data["side_b"]},
                }
            }
        }
        self.instance.title = f"{cleaned_data['side_a']} or {cleaned_data['side_b']}"
        cleaned_data["title"] = self.instance.title
        return cleaned_data


class PostGuideForm(AbstractPostForm):
    title = forms.CharField(
        label="Title",
        required=True,
        max_length=128,
        widget=forms.TextInput(
            attrs={
                "placeholder": "Club Guide: ******",
                "value": "Club Guide: ******",
            }
        ),
    )
    text = forms.CharField(
        label="Guide text",
        required=True,
        max_length=500000,
        initial="Below is a template you can edit however you like.\b\b"
                "Write a couple of introductory sentences: what is your city famous for, "
                "how did it come to be and why visit it?\n\n"
                "# City map\n\n"
                "Mark all the main places: the center, where to hang out, where to stay, where to eat, where to walk. "
                "You can use screenshots from hoodmaps.com or draw your own map, whichever is easier. "
                "You can even add several.\n\n"
                "# Key information\n\n"
                "- **Currency**\n"
                "   - [name, exchange rate and an easy way to remember it]\n"
                "- **Population**\n"
                "   - [number of people]\n"
                "- **Visas**\n"
                "   - [whether members need a visa or passport, and which]\n"
                "- **When is the best time to visit?**\n"
                "   - [month or season]\n"
                "- **What must you bring?**\n"
                "   - [a plug adapter, sunscreen, or nothing at all]\n"
                "- **How best to get from the airport?**\n"
                "   - [several options are fine, add approximate prices]\n"
                "- **How best to get around the city?**\n"
                "   - [get a transit ticket or use taxis?]\n"
                "- **How to call a taxi?**\n"
                "   - [app name or phone number]\n"
                "- **Is there food delivery?**\n"
                "   - [app name]\n"
                "- **Which tourist SIM card to buy?**\n"
                "   - [name and how to buy it]\n"
                "- **Can you pay by card everywhere?**\n"
                "   - [yes, or how much cash to withdraw]\n"
                "- **Is tap water drinkable?**\n"
                "   - [yes/no/your answer]\n"
                "- **Main grocery supermarkets?**\n"
                "   - [names and how they differ]\n"
                "- **Do people on the street speak English?**\n"
                "   - [and how to ask them for help]\n"
                "- **What you absolutely must see and try?**\n"
                "   - [places, people, phenomena]\n"
                "- **What to watch out for?**\n"
                "   - [places, people, phenomena]\n"
                "- **How much does one shawarma cost on average?**\n"
                "   - [in local currency]\n\n"
                "# The main tourist route\n\n"
                "...\n\n"
                "# Off-the-beaten-track routes\n\n"
                "...\n\n"
                "# Where to stay?\n\n"
                "...\n\n"
                "# Where and what to eat and drink?\n\n"
                "...\n\n"
                "# Where to go out in the evening?\n\n"
                "...\n\n"
                "# Optional: where else is worth visiting? Tips from locals\n\n"
                "...\n\n"
                "# Optional: what to buy and take home\n\n"
                "...\n\n"
                "# Optional: phrasebook and key phrases\n\n"
                "...\n\n",
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
            }
        ),
    )
    coauthors = SimpleArrayField(
        forms.CharField(max_length=32),
        max_length=10,
        label="Post co-authors",
        required=False,
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "room",
            "coauthors",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]


class PostThreadForm(AbstractPostForm):
    title = forms.CharField(
        label="Title",
        required=True,
        max_length=128,
        widget=forms.TextInput(attrs={"placeholder": "Title 🤙"}),
    )
    text = forms.CharField(
        label="Thread text",
        required=True,
        max_length=500000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
                "placeholder": "Dear Martin…"
            }
        ),
    )
    comment_template = forms.CharField(
        label="Comment template",
        required=True,
        max_length=5000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 5000,
                "class": "markdown-editor-full",
                "placeholder": "Markdown is supported and recommended here too"
            }
        ),
    )
    coauthors = SimpleArrayField(
        forms.CharField(max_length=32),
        max_length=10,
        label="Post co-authors",
        required=False,
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "comment_template",
            "room",
            "coauthors",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]


POST_TYPE_MAP = {
    Post.TYPE_INTRO: IntroForm,
    Post.TYPE_POST: PostTextForm,
    Post.TYPE_LINK: PostLinkForm,
    Post.TYPE_QUESTION: PostQuestionForm,
    Post.TYPE_PROJECT: PostProjectForm,
    Post.TYPE_BATTLE: PostBattleForm,
    Post.TYPE_EVENT: PostEventForm,
    Post.TYPE_GUIDE: PostGuideForm,
    Post.TYPE_THREAD: PostThreadForm,
    Post.TYPE_REQUEST: PostRequestForm,
}
