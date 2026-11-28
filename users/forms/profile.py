from django import forms
from django.forms import ModelForm

from common.data.countries import COUNTRIES
from posts.models.post import Post
from users.models.user import User
from common.forms import ImageUploadField


class ProfileEditForm(ModelForm):
    avatar = ImageUploadField(
        label="Avatar",
        required=False,
        resize=(512, 512),
        convert_to="jpg",
    )
    city = forms.CharField(
        label="City",
        required=True,
        max_length=120
    )
    country = forms.ChoiceField(
        label="Country",
        choices=COUNTRIES,
        required=True
    )
    latitude = forms.FloatField(
        label="Latitude",
        required=True,
    )
    longitude = forms.FloatField(
        label="Longitude",
        required=True,
    )
    geo = forms.JSONField(
        required=False
    )
    bio = forms.CharField(
        label="Links about you and so on",
        required=True,
        max_length=1024,
        widget=forms.Textarea(attrs={"maxlength": 1024}),
    )
    company = forms.CharField(
        label="Company",
        required=True,
        max_length=128
    )
    position = forms.CharField(
        label="Position or what you do",
        required=True,
        max_length=128
    )
    profile_publicity_level = forms.ChoiceField(
        label="Profile visibility level",
        choices=User.PUBLICITY_LEVELS,
        initial=User.PUBLICITY_LEVEL_NORMAL,
        widget=forms.RadioSelect(),
        required=False,
    )
    referer = forms.CharField(
        label="Who told you about the Club?",
        required=False,
        max_length=128,
    )

    class Meta:
        model = User
        fields = [
            "avatar",
            "company",
            "position",
            "city",
            "country",
            "bio",
            "geo",
            "profile_publicity_level",
            "referer",
        ]

    def clean(self):
        cleaned_data = super().clean()
        latitude = cleaned_data.get("latitude")
        longitude = cleaned_data.get("longitude")

        if latitude and longitude:
            cleaned_data["geo"] = {
                "latitude": latitude,
                "longitude": longitude,
                "precise": True,
            }
        else:
            cleaned_data["geo"] = None

        return cleaned_data

    def clean_profile_publicity_level(self):
        new_value = self.cleaned_data["profile_publicity_level"]
        old_value = self.instance.profile_publicity_level

        # update intro post visibility settings
        if new_value != old_value:
            if new_value == User.PUBLICITY_LEVEL_PUBLIC:
                Post.objects.filter(author=self.instance, type=Post.TYPE_INTRO).update(is_public=True)
            else:
                Post.objects.filter(author=self.instance, type=Post.TYPE_INTRO).update(is_public=False)

        return new_value


class NotificationsEditForm(ModelForm):
    email_digest_type = forms.ChoiceField(
        label="Email digest type",
        required=True,
        choices=User.EMAIL_DIGEST_TYPES,
        initial=User.EMAIL_DIGEST_TYPE_WEEKLY,
        widget=forms.RadioSelect(),
    )

    class Meta:
        model = User
        fields = [
            "email_digest_type",
        ]
