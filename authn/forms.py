from django import forms

from authn.models.openid import OAuth2App


class AppForm(forms.ModelForm):
    name = forms.CharField(
        label="App name",
        required=True,
    )

    description = forms.CharField(
        label="Description for users",
        required=True,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
            }
        ),
    )

    website = forms.URLField(
        label="Your website or bot URL",
        required=False,
    )

    redirect_uris = forms.CharField(
        label="Allowed OAuth callback URLs (comma-separated)",
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
            }
        ),
    )

    class Meta:
        model = OAuth2App
        fields = [
            "name",
            "description",
            "website",
            "redirect_uris",
        ]
