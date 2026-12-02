from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from collections import OrderedDict

from .models import Employee

User = get_user_model()


class EmployeeForm(forms.ModelForm):
    username = forms.CharField(max_length=150, label='Username')
    email = forms.EmailField(label='Email')
    employee_name = forms.CharField(
        label='Name',
        max_length=301,
        help_text="Enter the employee's full name.",
    )
    password = forms.CharField(
        label='Password',
        widget=forms.TextInput,
        required=False,
        help_text='Enter a password for the employee.',
    )

    class Meta:
        model = Employee
        fields = ['designation', 'joined_on', 'phone', 'address', 'emergency_contact', 'status']
        labels = {
            'designation': 'Role',
            'joined_on': 'Joining Date',
            'status': 'Employee status',
            'phone': 'Phone No',
            'emergency_contact': 'Emergency Contact No',
            'address': 'Address',
        }
        widgets = {'joined_on': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['designation'].queryset = (
            self.fields['designation'].queryset
            .filter(name__in=[
                'Web Developer',
                'Software Developer',
                'Software Engineer',
                'Business Analyst',
                'Software Testing',
            ])
            .select_related('department')
        )
        if self.instance.pk:
            self.fields['username'].initial = self.instance.user.username
            self.fields['email'].initial = self.instance.user.email
            self.fields['employee_name'].initial = self.instance.user.get_full_name()
            self.fields['password'].initial = self.instance.login_password
            self.fields['password'].help_text = 'Leave blank to keep the existing password.'
        else:
            self.fields['status'].initial = Employee.Status.ACTIVE
            self.fields['password'].required = True
            self.fields['password'].help_text = 'Set the employee login password.'

        ordered = OrderedDict()
        for name in [
            'employee_name',
            'designation',
            'joined_on',
            'phone',
            'address',
            'emergency_contact',
            'email',
            'status',
            'username',
            'password',
        ]:
            ordered[name] = self.fields[name]
        self.fields = ordered

    def clean_employee_name(self):
        name = ' '.join(self.cleaned_data['employee_name'].split())
        first_name, _, last_name = name.partition(' ')
        if len(first_name) > 150 or len(last_name) > 150:
            raise forms.ValidationError('First and last name must each be 150 characters or fewer.')
        return name

    def _employee_name_parts(self):
        name_parts = self.cleaned_data.get('employee_name', '').split(maxsplit=1)
        first_name = name_parts[0] if name_parts else ''
        last_name = name_parts[1] if len(name_parts) > 1 else ''
        return first_name, last_name

    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        if not username:
            email = self.cleaned_data.get('email', '')
            username = email.split('@', 1)[0] if email else 'employee'
        base_username = username
        suffix = 2
        users = User.objects.filter(username=username)
        if self.instance.pk:
            users = users.exclude(pk=self.instance.user_id)
        if users.exists():
            while User.objects.filter(username=username).exclude(pk=self.instance.user_id if self.instance.pk else None).exists():
                username = f'{base_username}{suffix}'
                suffix += 1
        return username

    def clean_password(self):
        password = self.cleaned_data.get('password')
        if password:
            first_name, last_name = self._employee_name_parts()
            user = User(
                username=self.cleaned_data.get('username', ''),
                email=self.cleaned_data.get('email', ''),
                first_name=first_name,
                last_name=last_name,
            )
            validate_password(password, user=user)
        return password

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('employee_name'):
            cleaned['first_name'], cleaned['last_name'] = self._employee_name_parts()
        designation = cleaned.get('designation')
        if designation:
            cleaned['department'] = designation.department
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        employee = super().save(commit=False)
        user = employee.user if employee.pk else User(role=User.Role.EMPLOYEE)
        username = self.cleaned_data.get('username', '').strip()
        email = self.cleaned_data['email']
        if not username or username == 'employee':
            username = email.split('@', 1)[0]
        base_username = username
        suffix = 2
        while User.objects.filter(username=username).exclude(pk=user.pk if user.pk else None).exists():
            username = f'{base_username}{suffix}'
            suffix += 1
        user.username = username
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        if self.cleaned_data.get('password'):
            user.set_password(self.cleaned_data['password'])
            employee.login_password = self.cleaned_data['password']
        if commit:
            user.save()
            employee.user = user
            employee.department = employee.designation.department
            employee.save()
            self.save_m2m()
        return employee


class EmployeeSelfServiceForm(forms.ModelForm):
    email = forms.EmailField(label='Email address')

    class Meta:
        model = Employee
        fields = ['phone', 'address', 'emergency_contact']
        labels = {'phone': 'Phone number', 'emergency_contact': 'Emergency contact'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].initial = self.instance.user.email

    @transaction.atomic
    def save(self, commit=True):
        employee = super().save(commit=commit)
        if commit:
            employee.user.email = self.cleaned_data['email']
            employee.user.save(update_fields=['email'])
        return employee