from datetime import date

from django.test import TestCase

from accounts.models import User
from departments.models import Department, Designation
from .forms import EmployeeForm


class EmployeePasswordValidationTests(TestCase):
    def setUp(self):
        self.department = Department.objects.create(name='Testing', code='TEST')
        self.designation = Designation.objects.filter(name='Business Analyst').first()
        if self.designation is None:
            self.designation = Designation.objects.create(
                department=self.department,
                name='Business Analyst',
            )

    def test_role_choices_include_only_allowed_roles(self):
        form = EmployeeForm()
        self.assertSetEqual(
            set(form.fields['designation'].queryset.values_list('name', flat=True)),
            {
                'Web Developer',
                'Software Developer',
                'Software Engineer',
                'Business Analyst',
                'Software Testing',
            },
        )

    def form_data(self, password, employee_name='Sample Employee'):
        return {
            'username': 'sample.employee',
            'email': 'sample.employee@example.test',
            'employee_name': employee_name,
            'password': password,
            'department': self.department.pk,
            'designation': self.designation.pk,
            'joined_on': date(2026, 1, 1),
            'status': 'ACTIVE',
            'phone': '',
            'address': '',
            'emergency_contact': '',
        }

    def test_new_employee_rejects_common_password(self):
        form = EmployeeForm(data=self.form_data('password123'))

        self.assertFalse(form.is_valid())
        self.assertIn('password', form.errors)

    def test_new_employee_saves_validated_password_as_hash(self):
        form = EmployeeForm(data=self.form_data('Fresh!Orchid847'))

        self.assertTrue(form.is_valid(), form.errors)
        employee = form.save()

        self.assertTrue(employee.user.check_password('Fresh!Orchid847'))
        self.assertFalse(employee.user.password == 'Fresh!Orchid847')
        self.assertEqual(employee.user.first_name, 'Sample')
        self.assertEqual(employee.user.last_name, 'Employee')

    def test_employee_name_can_contain_only_one_name(self):
        form = EmployeeForm(data=self.form_data('Fresh!Orchid847', employee_name='Madonna'))

        self.assertTrue(form.is_valid(), form.errors)
        employee = form.save()

        self.assertEqual(employee.user.first_name, 'Madonna')
        self.assertEqual(employee.user.last_name, '')

    def test_employee_name_rejects_parts_longer_than_user_name_fields(self):
        form = EmployeeForm(data=self.form_data('Fresh!Orchid847', employee_name='A' * 151))

        self.assertFalse(form.is_valid())
        self.assertIn('employee_name', form.errors)

    def test_employee_can_be_created_without_a_joining_date(self):
        data = self.form_data('Fresh!Orchid847')
        data['joined_on'] = ''
        form = EmployeeForm(data=data)

        self.assertFalse(form.fields['joined_on'].required)
        self.assertTrue(form.is_valid(), form.errors)
        employee = form.save()

        self.assertIsNone(employee.joined_on)

    def test_new_employee_form_requires_visible_password(self):
        data = self.form_data('')
        form = EmployeeForm(data=data)

        self.assertTrue(form.fields['password'].required)
        self.assertTrue(form.fields['password'].widget.input_type == 'text')
        self.assertFalse(form.is_valid())
        self.assertIn('password', form.errors)

    def test_new_employee_uses_entered_username_and_password(self):
        data = self.form_data('Fresh!Orchid847')
        data['username'] = 'mani.employee'
        form = EmployeeForm(data=data)

        self.assertTrue(form.is_valid(), form.errors)
        employee = form.save()

        self.assertEqual(employee.user.username, 'mani.employee')
        self.assertTrue(employee.user.check_password('Fresh!Orchid847'))
        self.assertEqual(employee.login_password, 'Fresh!Orchid847')

