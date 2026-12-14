from django.test import TestCase
from django.urls import reverse
from django.core.management import call_command
from django.core.management.base import CommandError
from unittest.mock import patch

from .models import User
from departments.models import Department, Designation
from employees.models import Employee, PerformanceNote


class ProfileTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='profile.admin',
            password='AdminProfile!842',
            first_name='Admin',
        )
        self.employee_user = User.objects.create_user(
            username='profile.employee',
            password='EmployeeProfile!842',
            first_name='Employee',
            role=User.Role.EMPLOYEE,
        )
        department = Department.objects.create(name='Profile Test', code='PRFTEST')
        designation = Designation.objects.create(
            department=department,
            name='Profile Analyst',
        )
        self.employee = Employee.objects.create(
            user=self.employee_user,
            department=department,
            designation=designation,
            phone='555-0100',
        )

    def test_admin_can_view_and_edit_own_profile_without_changing_role(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('profile'))

        self.assertContains(response, 'profile.admin')
        self.assertContains(response, 'Admin')

        response = self.client.post(reverse('profile_edit'), {
            'first_name': 'Updated',
            'last_name': 'Administrator',
            'email': 'updated.admin@example.test',
            'role': User.Role.EMPLOYEE,
        })

        self.assertRedirects(response, reverse('profile'))
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.first_name, 'Updated')
        self.assertEqual(self.admin.email, 'updated.admin@example.test')
        self.assertEqual(self.admin.role, User.Role.ADMIN)
        self.assertContains(self.client.get(reverse('profile')), 'updated.admin@example.test')

    def test_employee_can_edit_own_account_and_contact_profile(self):
        self.client.force_login(self.employee_user)
        response = self.client.get(reverse('profile'))
        self.assertContains(response, self.employee.employee_id)

        response = self.client.post(reverse('profile_edit'), {
            'first_name': 'Updated',
            'last_name': 'Employee',
            'email': 'updated.employee@example.test',
            'phone': '555-0199',
            'address': 'New address',
            'emergency_contact': 'Contact person',
            'role': User.Role.ADMIN,
        })

        self.assertRedirects(response, reverse('profile'))
        self.employee_user.refresh_from_db()
        self.employee.refresh_from_db()
        self.assertEqual(self.employee_user.email, 'updated.employee@example.test')
        self.assertEqual(self.employee_user.role, User.Role.EMPLOYEE)
        self.assertEqual(self.employee.phone, '555-0199')
        self.assertEqual(self.employee.address, 'New address')
        self.assertContains(self.client.get(reverse('profile')), 'New address')

    def test_profile_pages_require_authentication(self):
        for route in ['profile', 'profile_edit']:
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse('login'), response.url)

    def test_admin_quick_actions_render_sections_on_the_profile_url(self):
        self.client.force_login(self.admin)
        overview = self.client.get(reverse('profile'))
        sections = {
            'employees': 'Employees',
            'assets': 'Company Assets',
            'leaves': 'Leave Requests',
            'performance-notes': 'Performance Notes',
        }
        for section in sections:
            self.assertContains(overview, f'data-profile-section="{section}"')

        for section, heading in sections.items():
            with self.subTest(section=section):
                response = self.client.get(
                    reverse('profile'),
                    {'section': section},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.wsgi_request.path, reverse('profile'))
                self.assertContains(response, 'Quick Actions')
                self.assertContains(response, heading)

    def test_admin_can_add_edit_and_delete_employee_performance_notes(self):
        self.client.force_login(self.admin)
        profile_url = reverse('profile')
        add_response = self.client.post(profile_url, {
            'section': 'performance-notes',
            'action': 'save_note',
            'employee': self.employee.pk,
            'note': 'Strong collaboration.',
        })

        self.assertRedirects(
            add_response,
            f'{profile_url}?section=performance-notes',
        )
        note = PerformanceNote.objects.get(employee=self.employee)
        self.assertEqual(note.created_by, self.admin)

        edit_response = self.client.post(profile_url, {
            'section': 'performance-notes',
            'action': 'save_note',
            'note_id': note.pk,
            'employee': self.employee.pk,
            'note': 'Consistently strong collaboration.',
        })

        self.assertRedirects(
            edit_response,
            f'{profile_url}?section=performance-notes',
        )
        note.refresh_from_db()
        self.assertEqual(note.note, 'Consistently strong collaboration.')
        self.assertContains(
            self.client.get(profile_url, {'section': 'performance-notes'}),
            'Consistently strong collaboration.',
        )

        delete_response = self.client.post(profile_url, {
            'section': 'performance-notes',
            'action': 'delete_note',
            'note_id': note.pk,
        })

        self.assertRedirects(
            delete_response,
            f'{profile_url}?section=performance-notes',
        )
        self.assertFalse(PerformanceNote.objects.filter(pk=note.pk).exists())

    def test_non_admin_cannot_access_admin_quick_actions_or_manage_notes(self):
        self.client.force_login(self.employee_user)

        response = self.client.get(reverse('profile'))
        self.assertNotContains(response, 'Quick Actions')
        self.assertEqual(
            self.client.post(reverse('profile'), {
                'section': 'performance-notes',
                'action': 'save_note',
                'employee': self.employee.pk,
                'note': 'Unauthorized note.',
            }).status_code,
            403,
        )
        self.assertFalse(PerformanceNote.objects.exists())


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

    def test_password_change_validates_current_password_strength_and_confirmation(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('password_change'))
        self.assertContains(response, 'Current password')
        self.assertContains(response, 'Confirm new password')

        invalid_submissions = [
            (
                'IncorrectPassword!123',
                'FreshPassword!842',
                'FreshPassword!842',
                'old_password',
            ),
            (
                'OldPassword!783',
                'password',
                'password',
                'new_password2',
            ),
            (
                'OldPassword!783',
                'FreshPassword!842',
                'DifferentPassword!642',
                'new_password2',
            ),
        ]
        for current, new, confirmation, expected_error in invalid_submissions:
            with self.subTest(error=expected_error):
                response = self.client.post(reverse('password_change'), {
                    'old_password': current,
                    'new_password1': new,
                    'new_password2': confirmation,
                })
                self.assertEqual(response.status_code, 200)
                self.assertIn(expected_error, response.context['form'].errors)
                self.user.refresh_from_db()
                self.assertTrue(self.user.check_password('OldPassword!783'))

    def test_password_change_requires_authentication(self):
        response = self.client.get(reverse('password_change'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_admin_can_change_username_and_password(self):
        admin = User.objects.create_superuser(
            username='root.admin',
            password='OldAdmin!783',
            role=User.Role.ADMIN,
        )
        self.client.force_login(admin)

        response = self.client.post(reverse('admin_account_settings'), {
            'username': 'new.admin',
            'old_password': 'OldAdmin!783',
            'new_password1': 'NewAdmin!842',
            'new_password2': 'NewAdmin!842',
        })

        self.assertRedirects(response, reverse('dashboard'))
        admin.refresh_from_db()
        self.assertEqual(admin.username, 'new.admin')
        self.assertTrue(admin.check_password('NewAdmin!842'))

    def test_admin_can_change_own_password_from_change_password_page(self):
        admin = User.objects.create_superuser(
            username='password.admin',
            password='OldAdmin!783',
        )
        self.client.force_login(admin)

        response = self.client.post(reverse('password_change'), {
            'old_password': 'OldAdmin!783',
            'new_password1': 'UpdatedAdmin!945',
            'new_password2': 'UpdatedAdmin!945',
        })

        self.assertRedirects(response, reverse('dashboard'))
        admin.refresh_from_db()
        self.assertTrue(admin.check_password('UpdatedAdmin!945'))
        self.assertContains(self.client.get(reverse('dashboard')), 'Change password')

    def test_employee_cannot_change_another_users_admin_password(self):
        admin = User.objects.create_superuser(
            username='protected.admin',
            password='OldAdmin!783',
        )
        employee = User.objects.create_user(
            username='password.employee',
            password='EmployeePassword!123',
            role=User.Role.EMPLOYEE,
        )
        self.client.force_login(employee)

        response = self.client.post(reverse('password_change'), {
            'old_password': 'OldAdmin!783',
            'new_password1': 'UpdatedAdmin!945',
            'new_password2': 'UpdatedAdmin!945',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'old password was entered incorrectly')
        admin.refresh_from_db()
        self.assertTrue(admin.check_password('OldAdmin!783'))

    def test_admin_username_must_be_unique(self):
        admin = User.objects.create_superuser(
            username='root.admin',
            password='OldAdmin!783',
            role=User.Role.ADMIN,
        )
        User.objects.create_user(username='taken.admin', password='Password!123')
        self.client.force_login(admin)

        response = self.client.post(reverse('admin_account_settings'), {
            'username': 'taken.admin',
            'old_password': 'OldAdmin!783',
            'new_password1': 'NewAdmin!842',
            'new_password2': 'NewAdmin!842',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'already in use')


class RenderAdminBootstrapTests(TestCase):
    @patch.dict('os.environ', {
        'PREVIEW_ADMIN_USERNAME': 'preview.admin',
        'PREVIEW_ADMIN_PASSWORD': 'FreshAdmin!Password842',
        'PREVIEW_ADMIN_EMAIL': 'preview@example.test',
    })
    def test_creates_initial_admin(self):
        call_command('ensure_render_admin')

        admin = User.objects.get(username='preview.admin')
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.check_password('FreshAdmin!Password842'))

    @patch.dict('os.environ', {
        'PREVIEW_ADMIN_USERNAME': 'preview.admin',
        'PREVIEW_ADMIN_PASSWORD': 'AnotherAdmin!Password943',
        'PREVIEW_ADMIN_EMAIL': 'preview@example.test',
    })
    def test_existing_admin_password_is_not_reset_on_redeploy(self):
        admin = User.objects.create_superuser(
            username='preview.admin',
            password='OriginalAdmin!Password731',
        )

        call_command('ensure_render_admin')

        admin.refresh_from_db()
        self.assertTrue(admin.check_password('OriginalAdmin!Password731'))
        self.assertFalse(admin.check_password('AnotherAdmin!Password943'))

    @patch.dict('os.environ', {}, clear=True)
    def test_missing_bootstrap_credentials_fail_explicitly(self):
        with self.assertRaises(CommandError):
            call_command('ensure_render_admin')

    @patch.dict('os.environ', {}, clear=True)
    def test_existing_admin_allows_removing_bootstrap_credentials(self):
        User.objects.create_superuser(
            username='preview.admin',
            password='OriginalAdmin!Password731',
        )

        call_command('ensure_render_admin')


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
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'EMPLOYEE WORKSPACE')

    def test_employee_can_login_with_username(self):
        response = self.client.post(reverse('login'), {
            'username': self.user.username,
            'password': 'FreshPassword!842',
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'EMPLOYEE WORKSPACE')

    def test_employee_can_login_with_case_insensitive_employee_id(self):
        response = self.client.post(reverse('login'), {
            'username': self.employee.employee_id.lower(),
            'password': 'FreshPassword!842',
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'EMPLOYEE WORKSPACE')

    def test_employee_password_change_updates_hashed_user_password(self):
        self.user.set_password('FreshPassword!842')
        self.user.save()
        self.client.force_login(self.user)

        response = self.client.post(reverse('password_change'), {
            'old_password': 'FreshPassword!842',
            'new_password1': 'UpdatedPassword!945',
            'new_password2': 'UpdatedPassword!945',
        })

        self.assertRedirects(response, reverse('dashboard'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('UpdatedPassword!945'))

    def test_admin_can_login_and_access_admin_dashboard(self):
        admin = User.objects.create_superuser(
            username='root.admin',
            password='OldAdmin!783',
        )

        response = self.client.post(reverse('login'), {
            'username': admin.username,
            'password': 'OldAdmin!783',
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.wsgi_request.user.is_authenticated)
        self.assertEqual(response.wsgi_request.user.pk, admin.pk)
        self.assertContains(response, 'Welcome,')
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 200)

    def test_employee_role_without_profile_cannot_login(self):
        User.objects.create_user(
            username='orphan.employee',
            password='FreshPassword!842',
            role=User.Role.EMPLOYEE,
        )

        response = self.client.post(reverse('login'), {
            'username': 'orphan.employee',
            'password': 'FreshPassword!842',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'not linked to an employee record')
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_invalid_credentials_show_form_error(self):
        response = self.client.post(reverse('login'), {
            'username': 'employee.one',
            'password': 'IncorrectPassword!123',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'username or password was not recognized')
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_logout_clears_authenticated_session(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse('logout'), follow=True)

        self.assertRedirects(response, reverse('login'))
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_employee_cannot_open_admin_employee_creation_page(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('employee_create'))

        self.assertEqual(response.status_code, 403)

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
