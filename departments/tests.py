from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from employees.models import Employee
from .models import Department, Designation


class DefaultDepartmentDataTests(TestCase):
    def test_default_departments_and_designations_are_seeded(self):
        self.assertSetEqual(
            set(Designation.objects.values_list('name', flat=True)),
            {
                'Web Developer',
                'Software Developer',
                'Software Engineer',
                'Business Analyst',
                'Software Testing',
            },
        )

    def test_department_management_page_is_reachable_for_hr(self):
        hr = User.objects.create_user(username='department.hr', role=User.Role.HR)
        self.client.force_login(hr)

        response = self.client.get(reverse('department_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Departments and roles')

    def test_employee_cannot_open_department_management(self):
        employee = User.objects.create_user(
            username='department.employee',
            role=User.Role.EMPLOYEE,
        )
        self.client.force_login(employee)

        response = self.client.get(reverse('department_list'))

        self.assertEqual(response.status_code, 403)

    def test_hr_can_create_department_from_management_page(self):
        hr = User.objects.create_user(username='department.creator', role=User.Role.HR)
        self.client.force_login(hr)

        response = self.client.post(reverse('department_create'), {
            'name': 'Customer Success',
            'code': 'CSX',
            'description': 'Supports customers.',
        })

        self.assertRedirects(response, reverse('department_list'))
        self.assertTrue(Department.objects.filter(code='CSX').exists())

        department = Department.objects.get(code='CSX')
        response = self.client.post(
            reverse('department_update', args=[department.pk]),
            {
                'name': 'Customer Experience',
                'code': 'CEX',
                'description': 'Supports customers and users.',
            },
        )
        self.assertRedirects(response, reverse('department_list'))
        self.assertTrue(Department.objects.filter(code='CEX').exists())

    def test_hr_can_create_and_update_custom_designation(self):
        hr = User.objects.create_user(username='designation.manager', role=User.Role.HR)
        department = Department.objects.create(name='Data', code='DATA')
        self.client.force_login(hr)

        response = self.client.post(reverse('designation_create'), {
            'department': department.pk,
            'name': 'Data Engineer',
            'description': 'Builds data systems.',
        })

        self.assertRedirects(response, reverse('department_list'))
        designation = Designation.objects.get(
            department=department,
            name='Data Engineer',
        )

        response = self.client.post(
            reverse('designation_update', args=[designation.pk]),
            {
                'department': department.pk,
                'name': 'Senior Data Engineer',
                'description': 'Leads data systems.',
            },
        )

        self.assertRedirects(response, reverse('department_list'))
        designation.refresh_from_db()
        self.assertEqual(designation.name, 'Senior Data Engineer')

    def test_admin_can_delete_unused_department_and_designation(self):
        admin = User.objects.create_user(
            username='department.admin',
            role=User.Role.ADMIN,
        )
        department = Department.objects.create(name='Temporary', code='TEMP')
        designation = Designation.objects.create(
            department=department,
            name='Temporary Analyst',
        )
        self.client.force_login(admin)

        response = self.client.post(
            reverse('designation_delete', args=[designation.pk])
        )
        self.assertRedirects(response, reverse('department_list'))
        self.assertFalse(Designation.objects.filter(pk=designation.pk).exists())

        response = self.client.post(reverse('department_delete', args=[department.pk]))
        self.assertRedirects(response, reverse('department_list'))
        self.assertFalse(Department.objects.filter(pk=department.pk).exists())

    def test_department_and_designation_history_is_protected_from_delete(self):
        admin = User.objects.create_user(
            username='protected.department.admin',
            role=User.Role.ADMIN,
        )
        department = Department.objects.create(name='Protected', code='PROT')
        designation = Designation.objects.create(
            department=department,
            name='Protected Engineer',
        )
        employee_user = User.objects.create_user(
            username='protected.department.employee',
            role=User.Role.EMPLOYEE,
        )
        Employee.objects.create(
            user=employee_user,
            department=department,
            designation=designation,
        )
        self.client.force_login(admin)

        response = self.client.post(reverse('designation_delete', args=[designation.pk]))
        self.assertRedirects(response, reverse('department_list'))
        self.assertTrue(Designation.objects.filter(pk=designation.pk).exists())
        self.assertTrue(Department.objects.filter(pk=department.pk).exists())

        response = self.client.post(reverse('department_delete', args=[department.pk]))
        self.assertRedirects(response, reverse('department_list'))
        self.assertTrue(Department.objects.filter(pk=department.pk).exists())

    def test_designations_are_attached_to_their_own_department(self):
        self.assertFalse(Designation.objects.filter(department__isnull=True).exists())
