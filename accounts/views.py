from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import AuthenticationForm
from django.contrib import messages
from django.contrib.auth.views import PasswordChangeView
from django.urls import reverse_lazy
from django.contrib.auth.decorators import login_required
from django.contrib.auth import update_session_auth_hash
from django.shortcuts import redirect, render

from .forms import (
    AccountPasswordChangeForm,
    AdminAccountSettingsForm,
    ProfileForm,
)
from .models import User
from employees.models import Employee


class EmployeeAuthenticationForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'The username or password was not recognized.',
    }
    username = forms.CharField(
        max_length=254,
        label='Username or employee ID',
        widget=forms.TextInput(attrs={'autofocus': True}),
    )

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        employee = getattr(user, 'employee_profile', None)
        if user.role == User.Role.EMPLOYEE and employee is None:
            raise forms.ValidationError(
                'This employee account is not linked to an employee record.',
                code='missing_employee_profile',
            )
        if employee and employee.status == Employee.Status.INACTIVE:
            raise forms.ValidationError(
                'This employee account is inactive.',
                code='inactive',
            )

    def clean(self):
        identifier = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')

        if identifier and password:
            login_user = User.objects.filter(username=identifier).first()
            if login_user is None:
                matching_employees = list(
                    Employee.objects.select_related('user')
                    .filter(employee_id__iexact=identifier)[:2]
                )
                if len(matching_employees) == 1:
                    login_user = matching_employees[0].user
                elif not matching_employees:
                    matching_users = list(User.objects.filter(username__iexact=identifier)[:2])
                    if len(matching_users) == 1:
                        login_user = matching_users[0]

            username = login_user.username if login_user else identifier
            self.user_cache = authenticate(
                self.request,
                username=username,
                password=password,
            )
            if self.user_cache is None:
                raise forms.ValidationError(
                    self.error_messages['invalid_login'],
                    code='invalid_login',
                    params={'username': self.username_field.verbose_name},
                )
            self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data


class AccountPasswordChangeView(PasswordChangeView):
    template_name = 'shared/form.html'
    form_class = AccountPasswordChangeForm
    success_url = reverse_lazy('dashboard')
    extra_context = {'title': 'Change password', 'cancel_url': 'dashboard'}

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'Your password has been updated.')
        return response


@login_required
def profile_view(request):
    employee = getattr(request.user, 'employee_profile', None)
    return render(request, 'accounts/profile.html', {'employee': employee})


@login_required
def profile_edit(request):
    employee = getattr(request.user, 'employee_profile', None)
    form = ProfileForm(
        request.POST or None,
        user=request.user,
        employee=employee,
    )
    if form.is_valid():
        form.save()
        messages.success(request, 'Your profile has been updated.')
        return redirect('profile')
    return render(request, 'shared/form.html', {
        'form': form,
        'title': 'Edit profile',
        'cancel_url': 'profile',
    })


@login_required
def admin_account_settings(request):
    if not (request.user.is_superuser or request.user.role == User.Role.ADMIN):
        return redirect('dashboard')

    form = AdminAccountSettingsForm(request.user, request.POST or None)
    if form.is_valid():
        form.save()
        request.user.username = form.cleaned_data['username']
        request.user.save(update_fields=['username'])
        update_session_auth_hash(request, request.user)
        messages.success(request, 'Your username and password have been updated.')
        return redirect('dashboard')

    return render(request, 'shared/form.html', {
        'form': form,
        'title': 'Admin account settings',
        'cancel_url': 'dashboard',
    })
