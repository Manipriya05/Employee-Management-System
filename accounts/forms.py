from django import forms
from django.contrib.auth.forms import PasswordChangeForm
from django.db import transaction

from .models import User


class ProfileForm(forms.Form):
    first_name = forms.CharField(max_length=150, required=False, label='First name')
    last_name = forms.CharField(max_length=150, required=False, label='Last name')
    email = forms.EmailField(required=False, label='Email address')
    phone = forms.CharField(max_length=30, required=False, label='Phone number')
    address = forms.CharField(
        required=False,
        label='Address',
        widget=forms.Textarea(attrs={'rows': 3}),
    )
    emergency_contact = forms.CharField(
        max_length=100,
        required=False,
        label='Emergency contact',
    )

    def __init__(self, *args, user, employee=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.employee = employee
        self.fields['first_name'].initial = user.first_name
        self.fields['last_name'].initial = user.last_name
        self.fields['email'].initial = user.email
        if employee is not None:
            self.fields['phone'].initial = employee.phone
            self.fields['address'].initial = employee.address
            self.fields['emergency_contact'].initial = employee.emergency_contact
        else:
            del self.fields['phone']
            del self.fields['address']
            del self.fields['emergency_contact']

    @transaction.atomic
    def save(self):
        self.user.first_name = self.cleaned_data['first_name']
        self.user.last_name = self.cleaned_data['last_name']
        self.user.email = self.cleaned_data['email']
        self.user.save(update_fields=['first_name', 'last_name', 'email'])
        if self.employee is not None:
            self.employee.phone = self.cleaned_data['phone']
            self.employee.address = self.cleaned_data['address']
            self.employee.emergency_contact = self.cleaned_data['emergency_contact']
            self.employee.save(update_fields=['phone', 'address', 'emergency_contact'])
        return self.user


class AccountPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['old_password'].label = 'Current password'
        self.fields['new_password1'].label = 'New password'
        self.fields['new_password2'].label = 'Confirm new password'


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
