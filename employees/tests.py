from datetime import date
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from departments.models import Department, Designation
from .models import Employee
from .forms import EmployeeForm
from payroll.models import Payroll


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

    def test_employee_form_includes_custom_department_designations(self):
        designation = Designation.objects.create(
            department=self.department,
            name='Security Engineer',
        )

        form = EmployeeForm()

        self.assertIn(designation, form.fields['designation'].queryset)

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

    def test_new_employee_form_allows_blank_password_for_auto_generation(self):
        data = self.form_data('')
        form = EmployeeForm(data=data)

        self.assertFalse(form.fields['password'].required)
        self.assertEqual(form.fields['password'].widget.input_type, 'password')
        self.assertTrue(form.is_valid(), form.errors)

    def test_new_employee_uses_entered_username_and_password(self):
        data = self.form_data('Fresh!Orchid847')
        data['username'] = 'mani.employee'
        form = EmployeeForm(data=data)

        self.assertTrue(form.is_valid(), form.errors)
        employee = form.save()

        self.assertEqual(employee.user.username, 'mani.employee')
        self.assertTrue(employee.user.check_password('Fresh!Orchid847'))
        self.assertNotEqual(employee.user.password, 'Fresh!Orchid847')

    def test_editing_employee_does_not_change_existing_department(self):
        user = User.objects.create_user(username='department.preserved')
        employee = Employee.objects.create(
            user=user,
            department=self.department,
            designation=self.designation,
        )
        data = self.form_data('')
        data['employee_name'] = 'Updated Employee'
        form = EmployeeForm(data=data, instance=employee)

        self.assertTrue(form.is_valid(), form.errors)
        updated_employee = form.save()

        self.assertEqual(updated_employee.department_id, self.department.pk)


class EmployeeViewCrudTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='employee.manager',
            role=User.Role.ADMIN,
        )
        self.department = Department.objects.create(name='Employee CRUD', code='ECRUD')
        self.designation = Designation.objects.create(
            department=self.department,
            name='Operations Analyst',
        )
        self.client.force_login(self.admin)

    def employee_data(self, **overrides):
        data = {
            'employee_name': 'Taylor Employee',
            'designation': self.designation.pk,
            'joined_on': '2026-01-15',
            'phone': '555-0182',
            'address': 'Example address',
            'emergency_contact': 'Taylor Contact',
            'email': 'taylor.employee@example.test',
            'status': Employee.Status.ACTIVE,
            'username': 'taylor.employee',
            'password': 'Strong!Password842',
        }
        data.update(overrides)
        return data

    def test_add_employee_page_has_password_generation_and_copy_controls(self):
        response = self.client.get(reverse('employee_create'))

        self.assertTemplateUsed(response, 'shared/form.html')
        self.assertTrue(response.context['show_password_tools'])
        self.assertEqual(response['Cache-Control'], 'no-store')
        self.assertContains(response, 'Generate Password')
        self.assertContains(response, 'id="copy-password"')
        self.assertContains(response, 'crypto.getRandomValues')

    def test_create_update_and_delete_employee_with_linked_user(self):
        response = self.client.post(
            reverse('employee_create'),
            self.employee_data(),
        )
        employee = Employee.objects.get(user__username='taylor.employee')
        self.assertRedirects(
            response,
            reverse('employee_detail', args=[employee.pk]),
        )
        self.assertTrue(employee.user.check_password('Strong!Password842'))

        response = self.client.post(
            reverse('employee_update', args=[employee.pk]),
            self.employee_data(
                employee_name='Taylor Updated',
                username='taylor.employee',
                email='taylor.updated@example.test',
                password='',
                phone='555-0123',
            ),
        )
        self.assertRedirects(
            response,
            reverse('employee_detail', args=[employee.pk]),
        )
        employee.refresh_from_db()
        self.assertEqual(employee.phone, '555-0123')
        self.assertEqual(employee.user.email, 'taylor.updated@example.test')
        self.assertTrue(employee.user.check_password('Strong!Password842'))

        response = self.client.post(reverse('employee_delete', args=[employee.pk]))
        self.assertRedirects(response, reverse('employee_list'))
        self.assertFalse(Employee.objects.filter(pk=employee.pk).exists())
        self.assertFalse(User.objects.filter(username='taylor.employee').exists())

    @patch(
        'employees.forms.get_random_string',
        return_value='Auto!Generated-Password-953847',
    )
    def test_create_employee_generates_hashed_password_that_allows_login(
        self,
        generate_password,
    ):
        generated_password = generate_password.return_value
        response = self.client.post(
            reverse('employee_create'),
            self.employee_data(password=''),
        )

        employee = Employee.objects.get(user__username='taylor.employee')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'employees/detail.html')
        self.assertContains(response, generated_password)
        self.assertContains(response, 'Copy password')
        self.assertEqual(response['Cache-Control'], 'no-store')
        self.assertTrue(employee.user.check_password(generated_password))
        self.assertNotEqual(employee.user.password, generated_password)
        self.assertNotIn(
            generated_password,
            repr(dict(self.client.session.items())),
        )

        response = self.client.get(reverse('employee_detail', args=[employee.pk]))
        self.assertNotContains(response, generated_password)

        response = self.client.post(
            reverse('login'),
            {
                'username': employee.employee_id,
                'password': generated_password,
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'EMPLOYEE WORKSPACE')

    def test_browser_generated_password_is_hashed_and_shown_once(self):
        generated_password = 'BrowserGenerated_Password-5734Alpha'
        response = self.client.post(
            reverse('employee_create'),
            self.employee_data(
                password=generated_password,
                password_generated='1',
            ),
        )

        employee = Employee.objects.get(user__username='taylor.employee')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, generated_password)
        self.assertEqual(response['Cache-Control'], 'no-store')
        self.assertTrue(employee.user.check_password(generated_password))
        self.assertNotEqual(employee.user.password, generated_password)
        self.assertNotIn(
            generated_password,
            repr(dict(self.client.session.items())),
        )

        response = self.client.get(reverse('employee_detail', args=[employee.pk]))
        self.assertNotContains(response, generated_password)

    def test_employee_with_payroll_history_cannot_be_deleted(self):
        user = User.objects.create_user(username='historical.employee')
        employee = Employee.objects.create(
            user=user,
            department=self.department,
            designation=self.designation,
        )
        Payroll.objects.create(employee=employee, year=2026, month=12)

        response = self.client.post(reverse('employee_delete', args=[employee.pk]))

        self.assertRedirects(response, reverse('employee_list'))
        self.assertTrue(Employee.objects.filter(pk=employee.pk).exists())
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

    def test_employee_list_combines_search_and_all_filters(self):
        matching_user = User.objects.create_user(
            username='filters.match',
            first_name='Taylor',
            last_name='Match',
        )
        matching = Employee.objects.create(
            user=matching_user,
            department=self.department,
            designation=self.designation,
            joined_on=date(2025, 3, 14),
            status=Employee.Status.ACTIVE,
        )

        other_department = Department.objects.create(
            name='Other Employee Dept',
            code='OED',
        )
        other_department_role = Designation.objects.create(
            department=other_department,
            name='Support Analyst',
        )
        other_department_user = User.objects.create_user(
            username='filters.other_department',
            first_name='Taylor',
            last_name='Other',
        )
        Employee.objects.create(
            user=other_department_user,
            department=other_department,
            designation=other_department_role,
            joined_on=date(2025, 3, 14),
            status=Employee.Status.ACTIVE,
        )

        response = self.client.get(
            reverse('employee_list'),
            {
                'q': 'Taylor',
                'role': self.designation.name,
                'status': Employee.Status.ACTIVE,
                'joined_month': '2025-03',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context['employees'].values_list('pk', flat=True)),
            [matching.pk],
        )
        self.assertNotIn('department', response.context['filter_form'].fields)
        self.assertEqual(response.context['filter_form']['role'].value(), self.designation.name)
        self.assertEqual(response.context['filter_form']['status'].value(), Employee.Status.ACTIVE)
        self.assertEqual(response.context['filter_form']['joined_month'].value(), '2025-03')

    def test_employee_list_shows_no_records_found_for_no_matches(self):
        response = self.client.get(reverse('employee_list'), {'q': 'No matching employee'})

        self.assertContains(response, 'No records found.')

