import csv
from io import StringIO

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from departments.models import Department, Designation
from employees.models import Employee
from leaves.models import LeaveRequest, LeaveType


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
        admin_user = User.objects.create_user(
            username='report.admin',
            role=User.Role.ADMIN,
        )
        self.client.force_login(admin_user)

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
            'available-assets',
        ):
            with self.subTest(report_type=report_type):
                response = self.client.get(
                    reverse('export_report', args=[report_type])
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')


class EmployeeAndLeaveReportPageTests(TestCase):
    def setUp(self):
        self.department = Department.objects.create(name='Report Pages', code='RPAGES')
        self.designation = Designation.objects.create(
            department=self.department,
            name='Report Analyst',
        )
        self.leave_type = LeaveType.objects.create(name='Report Leave', code='RPT')
        self.alex = self.create_employee('alex.report', 'Alex', 'Example')
        self.jamie = self.create_employee('jamie.report', 'Jamie', 'Other')
        LeaveRequest.objects.create(
            employee=self.alex,
            leave_type=self.leave_type,
            start_date='2026-12-10',
            end_date='2026-12-11',
            reason='Personal',
        )
        LeaveRequest.objects.create(
            employee=self.jamie,
            leave_type=self.leave_type,
            start_date='2026-12-12',
            end_date='2026-12-12',
            reason='Appointment',
        )
        self.client.force_login(
            User.objects.create_user(username='report.pages.admin', role=User.Role.ADMIN)
        )

    def create_employee(self, username, first_name, last_name):
        user = User.objects.create_user(
            username=username,
            first_name=first_name,
            last_name=last_name,
            role=User.Role.EMPLOYEE,
        )
        return Employee.objects.create(
            user=user,
            department=self.department,
            designation=self.designation,
        )

    def test_report_pages_render_records_without_starting_a_download(self):
        employee_response = self.client.get(reverse('employee_list_report'))
        leave_response = self.client.get(reverse('leave_request_report'))

        self.assertEqual(employee_response.status_code, 200)
        self.assertEqual(leave_response.status_code, 200)
        self.assertNotIn('attachment', employee_response.get('Content-Disposition', ''))
        self.assertNotIn('attachment', leave_response.get('Content-Disposition', ''))
        self.assertContains(employee_response, 'Alex Example')
        self.assertContains(employee_response, 'Jamie Other')
        self.assertContains(leave_response, 'Alex Example')
        self.assertContains(leave_response, 'Jamie Other')
        self.assertContains(employee_response, 'Download CSV')
        self.assertContains(leave_response, 'Download CSV')
        self.assertNotContains(employee_response, 'Filter By')
        self.assertNotContains(leave_response, 'Filter By')
        self.assertContains(
            employee_response,
            reverse('export_report_record', args=['employees', self.alex.pk]),
        )
        self.assertContains(
            leave_response,
            reverse(
                'export_report_record',
                args=['leaves', self.alex.leave_requests.first().pk],
            ),
        )

    def test_csv_exports_only_include_names_matching_the_search(self):
        employee_response = self.client.get(
            reverse('export_report', args=['employees']),
            {'q': 'alex example'},
        )
        leave_response = self.client.get(
            reverse('export_report', args=['leaves']),
            {'q': 'alex example'},
        )
        employee_rows = list(csv.reader(StringIO(employee_response.content.decode('utf-8'))))
        leave_rows = list(csv.reader(StringIO(leave_response.content.decode('utf-8'))))

        self.assertEqual([row[1] for row in employee_rows[1:]], ['Alex Example'])
        self.assertEqual([row[1] for row in leave_rows[1:]], ['Alex Example'])
        self.assertIn('filename="employees-report.csv"', employee_response['Content-Disposition'])
        self.assertIn('filename="leaves-report.csv"', leave_response['Content-Disposition'])

    def test_individual_csv_exports_contain_only_the_selected_record(self):
        leave = LeaveRequest.objects.get(employee=self.jamie)
        employee_response = self.client.get(
            reverse('export_report_record', args=['employees', self.jamie.pk]),
        )
        leave_response = self.client.get(
            reverse('export_report_record', args=['leaves', leave.pk]),
        )
        employee_rows = list(csv.reader(StringIO(employee_response.content.decode('utf-8'))))
        leave_rows = list(csv.reader(StringIO(leave_response.content.decode('utf-8'))))

        self.assertEqual([row[1] for row in employee_rows[1:]], ['Jamie Other'])
        self.assertEqual([row[1] for row in leave_rows[1:]], ['Jamie Other'])
        self.assertEqual(employee_rows[1][0], self.jamie.employee_id)
        self.assertEqual(leave_rows[1][2], 'Report Leave')
        self.assertEqual(leave_rows[1][3], '2026-12-12')
        self.assertIn(
            f'filename="employee_{self.jamie.employee_id}.csv"',
            employee_response['Content-Disposition'],
        )
        self.assertIn(
            f'filename="leave_request_{leave.pk:03}.csv"',
            leave_response['Content-Disposition'],
        )

    def test_employee_and_leave_downloads_are_admin_only(self):
        hr_user = User.objects.create_user(username='report.pages.hr', role=User.Role.HR)
        self.client.force_login(hr_user)

        employee_page = self.client.get(reverse('employee_list_report'))
        leave_page = self.client.get(reverse('leave_request_report'))
        employee_download = self.client.get(
            reverse('export_report', args=['employees']),
        )
        leave_bulk_download = self.client.get(
            reverse('export_report', args=['leaves']),
        )
        employee_individual_download = self.client.get(
            reverse('export_report_record', args=['employees', self.alex.pk]),
        )
        leave_download = self.client.get(
            reverse('export_report_record', args=['leaves', self.alex.leave_requests.first().pk]),
        )

        self.assertNotContains(employee_page, 'Download CSV')
        self.assertNotContains(leave_page, 'Download CSV')
        self.assertEqual(employee_download.status_code, 403)
        self.assertEqual(leave_bulk_download.status_code, 403)
        self.assertEqual(employee_individual_download.status_code, 403)
        self.assertEqual(leave_download.status_code, 403)
