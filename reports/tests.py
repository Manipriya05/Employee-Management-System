import csv
from io import StringIO

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from departments.models import Department, Designation
from employees.models import Employee


class EmployeeReportTests(TestCase):
    def test_csv_formulas_are_neutralized(self):
        department = Department.objects.create(name='Report Test', code='RPT')
        designation = Designation.objects.first()
        user = User.objects.create_user(
            username='formula.employee',
            first_name='=HYPERLINK("https://example.test")',
            role=User.Role.EMPLOYEE,
        )
        Employee.objects.create(
            user=user,
            department=department,
            designation=designation,
        )
        hr_user = User.objects.create_user(
            username='report.hr',
            role=User.Role.HR,
        )
        self.client.force_login(hr_user)

        response = self.client.get(reverse('export_report', args=['employees']))
        rows = list(csv.reader(StringIO(response.content.decode('utf-8'))))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(rows[1][1], '\'=HYPERLINK("https://example.test")')

    def test_all_report_routes_return_csv_for_admins(self):
        admin = User.objects.create_user(
            username='reports.admin',
            role=User.Role.ADMIN,
        )
        self.client.force_login(admin)

        for report_type in (
            'employees',
            'leaves',
            'payroll',
            'assets',
            'departments',
            'available-assets',
        ):
            with self.subTest(report_type=report_type):
                response = self.client.get(
                    reverse('export_report', args=[report_type])
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
