from django.test import TestCase
from django.urls import reverse

from .models import User
from departments.models import Department, Designation
from employees.models import Employee


class PasswordChangeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='hr.manager',
            password='OldPassword!783',
            role=User.Role.HR,
        )

    def test_authenticated_user_can_change_password(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('password_change'), {
            'old_password': 'OldPassword!783',
            'new_password1': 'FreshPassword!842',
            'new_password2': 'FreshPassword!842',
        })

        self.assertRedirects(response, reverse('dashboard'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('FreshPassword!842'))
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

    def test_password_change_requires_authentication(self):
        response = self.client.get(reverse('password_change'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)


class EmployeeLoginTests(TestCase):
    def setUp(self):
        department = Department.objects.filter(code='OPS').first()
        if department is None:
            department = Department.objects.create(name='Operations', code='OPS')
        designation = Designation.objects.filter(
            name='Business Analyst',
        ).first()
        if designation is None:
            designation = Designation.objects.create(
                department=department,
                name='Business Analyst',
            )
        self.user = User.objects.create_user(
            username='employee.one',
            password='FreshPassword!842',
            role=User.Role.EMPLOYEE,
        )
        self.employee = Employee.objects.create(
            user=self.user,
            department=department,
            designation=designation,
        )

    def test_employee_can_login_with_employee_id(self):
        response = self.client.post(reverse('login'), {
            'username': self.employee.employee_id,
            'password': 'FreshPassword!842',
        })

        self.assertRedirects(response, reverse('dashboard'))

    def test_inactive_employee_cannot_login(self):
        self.employee.status = Employee.Status.INACTIVE
        self.employee.save()

        response = self.client.post(reverse('login'), {
            'username': self.employee.employee_id,
            'password': 'FreshPassword!842',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'inactive')
        self.assertFalse(response.wsgi_request.user.is_authenticated)
