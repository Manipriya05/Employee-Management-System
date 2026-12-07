from django import forms
from django.contrib.auth.forms import PasswordChangeForm

from .models import User


class AdminAccountSettingsForm(PasswordChangeForm):
    username = forms.CharField(max_length=150, label='Username')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].initial = self.user.username

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if not username:
            raise forms.ValidationError('Enter a username.')
        if User.objects.filter(username__iexact=username).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError('This username is already in use.')
        return username
