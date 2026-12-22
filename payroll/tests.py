from datetime import date, datetime, timezone as datetime_timezone

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from departments.models import Department, Designation
from employees.models import Employee
from leaves.models import LeaveRequest, LeaveType
from .forms import PayrollForm, SalaryStructureForm
from .models import Payroll, Payslip, SalaryStructure


class SalaryDetailsVisibilityTests(TestCase):
    def setUp(self):
        department = Department.objects.create(name='Payroll Test', code='PAYTEST')
        designation = Designation.objects.create(department=department, name='Payroll Tester')
        self.hr_user = User.objects.create_user(username='payroll_hr', password='pass12345', role=User.Role.HR)
        self.admin_user = User.objects.create_user(username='payroll_admin', password='pass12345', role=User.Role.ADMIN)
        employee_user = User.objects.create_user(
            username='payroll_employee',
            password='pass12345',
            first_name='Payroll',
            last_name='Employee',
            role=User.Role.EMPLOYEE,
        )
        self.employee = Employee.objects.create(
            user=employee_user,
            department=department,
            designation=designation,
            joined_on=date(2024, 1, 15),
        )

    def test_payslip_download_requires_authentication(self):
        payroll = Payroll.objects.create(
            employee=self.employee,
            year=2026,
            month=12,
        )

        response = self.client.get(reverse('payslip_download', args=[payroll.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_employee_can_download_only_paid_credited_own_payslip(self):
        pending_payroll = Payroll.objects.create(
            employee=self.employee,
            year=2026,
            month=11,
        )
        paid_payroll = Payroll.objects.create(
            employee=self.employee,
            year=2026,
            month=12,
            status=Payroll.Status.PAID,
            paid_at=datetime(2026, 12, 16, 12, 30, tzinfo=datetime_timezone.utc),
        )
        other_user = User.objects.create_user(username='other_payslip_employee')
        other_employee = Employee.objects.create(
            user=other_user,
            department=self.employee.department,
            designation=self.employee.designation,
            joined_on=date(2024, 2, 1),
        )
        other_payroll = Payroll.objects.create(
            employee=other_employee,
            year=2026,
            month=12,
            status=Payroll.Status.PAID,
            paid_at=datetime(2026, 12, 16, 12, 30, tzinfo=datetime_timezone.utc),
        )
        self.client.force_login(self.employee.user)

        pending_response = self.client.get(reverse('payslip_download', args=[pending_payroll.pk]))
        other_response = self.client.get(reverse('payslip_download', args=[other_payroll.pk]))
        paid_response = self.client.get(reverse('payslip_download', args=[paid_payroll.pk]))

        self.assertEqual(pending_response.status_code, 403)
        self.assertEqual(other_response.status_code, 403)
        self.assertEqual(paid_response.status_code, 200)
        self.assertIn('Final Net Salary', paid_response.content.decode())
        self.assertEqual(Payslip.objects.filter(payroll=paid_payroll).count(), 1)

    def test_salary_and_payroll_forms_validate_amounts_and_periods(self):
        salary_form = SalaryStructureForm(data={
            'employee': self.employee.pk,
            'basic': '100.00',
            'other_deductions': '101.00',
        })
        negative_salary_form = SalaryStructureForm(data={
            'employee': self.employee.pk,
            'basic': '-1.00',
            'other_deductions': '0.00',
        })
        payroll_form = PayrollForm(
            data={
                'employee': self.employee.pk,
                'basic': '500.00',
                'other_deductions': '501.00',
                'period_date': 'not-a-date',
            },
            include_salary_fields=True,
        )

        self.assertFalse(salary_form.is_valid())
        self.assertIn('other_deductions', salary_form.errors)
        self.assertFalse(negative_salary_form.is_valid())
        self.assertIn('basic', negative_salary_form.errors)
        self.assertFalse(payroll_form.is_valid())
        self.assertIn('period_date', payroll_form.errors)
        self.assertIn('other_deductions', payroll_form.errors)
        self.assertNotIn('year', payroll_form.fields)
        self.assertNotIn('month', payroll_form.fields)
        self.assertEqual(payroll_form.fields['basic'].widget.input_type, 'text')
        self.assertEqual(payroll_form.fields['other_deductions'].widget.input_type, 'text')

    def test_salary_month_input_is_accepted_as_the_first_day_of_month(self):
        form = PayrollForm(
            data={
                'employee': self.employee.pk,
                'basic': '500.00',
                'other_deductions': '0.00',
                'period_date': '2025-02',
            },
            include_salary_fields=True,
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['period_date'], date(2025, 2, 1))

    def test_saved_salary_details_are_displayed_on_payroll_page(self):
        self.client.force_login(self.hr_user)

        response = self.client.post(reverse('salary_structure'), {
            'employee': self.employee.pk,
            'basic': '5000.00',
            'other_deductions': '50.00',
        })

        self.assertRedirects(response, reverse('payroll_list'))
        response = self.client.get(reverse('payroll_list'))
        self.assertContains(response, 'Saved salary details')
        self.assertContains(response, 'Payroll Employee')
        self.assertContains(response, '5,000.00')
        self.assertContains(response, '50.00')
        self.assertContains(response, '4,950.00')
        self.assertEqual(SalaryStructure.objects.count(), 1)
        self.assertEqual(Payroll.objects.count(), 0)

    def test_admin_can_generate_salary_and_view_all_employees(self):
        other_user = User.objects.create_user(
            username='second_payroll_employee',
            password='pass12345',
            first_name='Second',
            last_name='Employee',
            role=User.Role.EMPLOYEE,
        )
        other_employee = Employee.objects.create(
            user=other_user,
            department=self.employee.department,
            designation=self.employee.designation,
            joined_on=date(2024, 2, 1),
        )

        self.client.force_login(self.admin_user)
        response = self.client.get(reverse('payroll_create'))
        self.assertContains(response, 'Basic salary')
        self.assertContains(response, 'Other deductions')

        response = self.client.post(reverse('payroll_create'), {
            'employee': self.employee.pk,
            'basic': '6000.00',
            'other_deductions': '100.00',
            'period_date': '2025-02-01',
        })

        self.assertRedirects(response, reverse('payroll_list'))
        structure = SalaryStructure.objects.get(employee=self.employee)
        payroll = Payroll.objects.get(employee=self.employee)
        self.assertEqual(structure.basic, 6000)
        self.assertEqual(structure.other_deductions, 100)
        self.assertEqual(payroll.basic, 6000)
        self.assertEqual(payroll.deductions, 100)
        self.assertEqual(payroll.net, 5900)
        self.assertEqual((payroll.year, payroll.month), (2025, 2))

        response = self.client.get(reverse('payroll_list'))
        self.assertContains(response, 'Monthly salary for all employees')
        self.assertContains(response, 'Payroll Employee')
        self.assertContains(response, 'Second Employee')
        self.assertContains(response, 'Not generated')
        self.assertContains(response, 'SALARY CREDITED DATE')
        self.assertContains(response, 'Not credited yet')

        response = self.client.get(reverse('salary_structure'))
        self.assertContains(response, 'Generated monthly salaries')
        self.assertContains(response, '5,900.00')
        self.assertContains(response, '01 Feb 2025')
        self.assertContains(response, '<th>DATE</th>', html=True)
        self.assertNotContains(response, 'Basic salary')
        self.assertNotContains(response, 'Other deductions')
        self.assertNotContains(response, 'Second Employee')

    def test_admin_search_filters_salary_details_and_payslip_records(self):
        other_user = User.objects.create_user(
            username='second_payroll_employee',
            password='pass12345',
            first_name='Second',
            last_name='Employee',
            role=User.Role.EMPLOYEE,
        )
        other_employee = Employee.objects.create(
            user=other_user,
            department=self.employee.department,
            designation=self.employee.designation,
            joined_on=date(2024, 2, 1),
        )
        SalaryStructure.objects.create(employee=self.employee, basic=5000, other_deductions=0)
        SalaryStructure.objects.create(employee=other_employee, basic=6000, other_deductions=0)
        Payroll.objects.create(employee=self.employee, year=2025, month=2)
        Payroll.objects.create(employee=other_employee, year=2025, month=2)
        self.client.force_login(self.admin_user)

        response = self.client.get(reverse('payroll_list'), {'q': 'Second Employee'})

        self.assertContains(response, 'Second Employee')
        self.assertContains(response, 'payrollEmployeeSearch')
        self.assertEqual(len(response.context['salary_details']), 1)
        self.assertEqual(response.context['salary_details'][0]['employee'], other_employee)
        self.assertEqual(list(response.context['payroll_records']), [Payroll.objects.get(employee=other_employee)])

    def test_salary_generation_calculates_only_approved_cl_sl_lop(self):
        casual_leave = LeaveType.objects.get(code='CL')
        sick_leave = LeaveType.objects.get(code='SL')
        wfh = LeaveType.objects.get(code='WFH')
        for leave_type, start, end, status in (
            (casual_leave, date(2025, 2, 3), date(2025, 2, 4), LeaveRequest.Status.APPROVED),
            (sick_leave, date(2025, 2, 5), date(2025, 2, 5), LeaveRequest.Status.APPROVED),
            (wfh, date(2025, 2, 6), date(2025, 2, 8), LeaveRequest.Status.APPROVED),
            (casual_leave, date(2025, 2, 9), date(2025, 2, 9), LeaveRequest.Status.PENDING),
            (sick_leave, date(2025, 2, 10), date(2025, 2, 10), LeaveRequest.Status.REJECTED),
        ):
            LeaveRequest.objects.create(
                employee=self.employee,
                leave_type=leave_type,
                start_date=start,
                end_date=end,
                reason='Payroll LOP test',
                status=status,
            )
        self.client.force_login(self.admin_user)

        response = self.client.post(reverse('payroll_create'), {
            'employee': self.employee.pk,
            'basic': '6000.00',
            'other_deductions': '100.00',
            'period_date': '2025-02-01',
        })

        self.assertRedirects(response, reverse('payroll_list'))
        payroll = Payroll.objects.get(employee=self.employee, year=2025, month=2)
        self.assertEqual(payroll.cl_sl_days, 3)
        self.assertEqual(payroll.lop_days, 1)
        self.assertEqual(payroll.lop_deduction, 200)
        self.assertEqual(payroll.other_deductions, 100)
        self.assertEqual(payroll.deductions, 300)
        self.assertEqual(payroll.net, 5700)

        response = self.client.get(reverse('payroll_list'))
        self.assertContains(response, 'CL + SL USED')
        self.assertContains(response, 'LOP DAYS')
        self.assertContains(response, 'LOP DEDUCTION')
        self.assertContains(response, '100.00')
        self.assertContains(response, '200.00')
        self.assertContains(response, '5,700.00')

        response = self.client.get(reverse('payslip_download', args=[payroll.pk]))
        payslip = response.content.decode()
        self.assertIn('CL + SL Used,3.0', payslip)
        self.assertIn('LOP Deduction,200.00', payslip)
        self.assertIn('Other Deductions,100.00', payslip)
        self.assertIn('Final Net Salary,5700.00', payslip)

    def test_half_day_lop_is_rounded_from_monthly_basic_over_thirty(self):
        SalaryStructure.objects.create(
            employee=self.employee,
            basic=6000,
            other_deductions=0,
        )
        casual_leave = LeaveType.objects.get(code='CL')
        sick_leave = LeaveType.objects.get(code='SL')
        for leave_type, start, end, duration in (
            (casual_leave, date(2025, 2, 3), date(2025, 2, 4), LeaveRequest.Duration.FULL_DAY),
            (sick_leave, date(2025, 2, 5), date(2025, 2, 5), LeaveRequest.Duration.HALF_DAY),
        ):
            LeaveRequest.objects.create(
                employee=self.employee,
                leave_type=leave_type,
                start_date=start,
                end_date=end,
                duration=duration,
                reason='Half-day LOP test',
                status=LeaveRequest.Status.APPROVED,
            )

        payroll = Payroll.objects.create(
            employee=self.employee,
            year=2025,
            month=2,
        )

        self.assertEqual(payroll.lop_days, 0.5)
        self.assertEqual(payroll.lop_deduction, 100)
        self.assertEqual(payroll.net, 5900)

    def test_generated_salary_snapshot_is_not_recalculated_on_later_updates(self):
        structure = SalaryStructure.objects.create(
            employee=self.employee,
            basic=6000,
            other_deductions=100,
        )
        casual_leave = LeaveType.objects.get(code='CL')
        sick_leave = LeaveType.objects.get(code='SL')
        for leave_type, start, end in (
            (casual_leave, date(2025, 2, 3), date(2025, 2, 4)),
            (sick_leave, date(2025, 2, 5), date(2025, 2, 5)),
        ):
            LeaveRequest.objects.create(
                employee=self.employee,
                leave_type=leave_type,
                start_date=start,
                end_date=end,
                reason='Snapshot test',
                status=LeaveRequest.Status.APPROVED,
            )
        payroll = Payroll.objects.create(
            employee=self.employee,
            year=2025,
            month=2,
        )

        LeaveRequest.objects.filter(employee=self.employee).update(
            status=LeaveRequest.Status.CANCELLED,
        )
        structure.basic = 9000
        structure.save(update_fields=['basic'])
        payroll.status = Payroll.Status.PAID
        payroll.save(update_fields=['status'])
        payroll.refresh_from_db()

        self.assertEqual(payroll.basic, 6000)
        self.assertEqual(payroll.lop_days, 1)
        self.assertEqual(payroll.lop_deduction, 200)
        self.assertEqual(payroll.deductions, 300)
        self.assertEqual(payroll.net, 5700)

    def test_preview_recalculates_for_employee_and_month_and_excludes_unapproved_leave(self):
        SalaryStructure.objects.create(
            employee=self.employee,
            basic=6000,
            other_deductions=100,
        )
        casual_leave = LeaveType.objects.get(code='CL')
        sick_leave = LeaveType.objects.get(code='SL')
        wfh = LeaveType.objects.get(code='WFH')
        for leave_type, start, end, status, duration in (
            (casual_leave, date(2025, 2, 3), date(2025, 2, 4), LeaveRequest.Status.APPROVED, None),
            (sick_leave, date(2025, 2, 5), date(2025, 2, 5), LeaveRequest.Status.APPROVED, None),
            (wfh, date(2025, 2, 6), date(2025, 2, 10), LeaveRequest.Status.APPROVED, None),
            (casual_leave, date(2025, 2, 11), date(2025, 2, 14), LeaveRequest.Status.PENDING, None),
            (sick_leave, date(2025, 2, 15), date(2025, 2, 18), LeaveRequest.Status.REJECTED, None),
            (sick_leave, date(2025, 3, 5), date(2025, 3, 5), LeaveRequest.Status.APPROVED, LeaveRequest.Duration.HALF_DAY),
            (casual_leave, date(2025, 4, 1), date(2025, 4, 2), LeaveRequest.Status.APPROVED, None),
            (sick_leave, date(2025, 4, 3), date(2025, 4, 4), LeaveRequest.Status.APPROVED, None),
            (casual_leave, date(2025, 5, 1), date(2025, 5, 1), LeaveRequest.Status.APPROVED, None),
            (sick_leave, date(2025, 5, 2), date(2025, 5, 2), LeaveRequest.Status.APPROVED, None),
            (wfh, date(2025, 6, 1), date(2025, 6, 5), LeaveRequest.Status.APPROVED, None),
        ):
            LeaveRequest.objects.create(
                employee=self.employee,
                leave_type=leave_type,
                start_date=start,
                end_date=end,
                duration=duration,
                reason='Payroll preview test',
                status=status,
            )
        second_user = User.objects.create_user(username='preview_other_employee')
        other_employee = Employee.objects.create(
            user=second_user,
            department=self.employee.department,
            designation=self.employee.designation,
            joined_on=date(2024, 2, 1),
        )
        SalaryStructure.objects.create(employee=other_employee, basic=3000)
        LeaveRequest.objects.create(
            employee=other_employee,
            leave_type=casual_leave,
            start_date=date(2025, 2, 3),
            end_date=date(2025, 2, 5),
            reason='Employee-specific preview test',
            status=LeaveRequest.Status.APPROVED,
        )

        self.client.force_login(self.admin_user)
        response = self.client.get(reverse('payroll_create'))
        self.assertContains(response, 'Salary preview')
        self.assertContains(response, 'type="month"')

        february = self.client.get(reverse('payroll_preview'), {
            'employee': self.employee.pk,
            'period_date': '2025-02',
        }).json()
        march = self.client.get(reverse('payroll_preview'), {
            'employee': self.employee.pk,
            'period_date': '2025-03',
        }).json()
        april = self.client.get(reverse('payroll_preview'), {
            'employee': self.employee.pk,
            'period_date': '2025-04',
        }).json()
        may = self.client.get(reverse('payroll_preview'), {
            'employee': self.employee.pk,
            'period_date': '2025-05',
        }).json()
        june = self.client.get(reverse('payroll_preview'), {
            'employee': self.employee.pk,
            'period_date': '2025-06',
        }).json()
        other_employee_data = self.client.get(reverse('payroll_preview'), {
            'employee': other_employee.pk,
            'period_date': '2025-02',
        }).json()

        self.assertEqual(february['cl_sl_days'], '3.0')
        self.assertEqual(february['wfh_days'], '5.0')
        self.assertEqual(february['lop_days'], '1.0')
        self.assertEqual(february['lop_deduction'], '200.00')
        self.assertEqual(march['cl_sl_days'], '0.5')
        self.assertEqual(march['lop_days'], '0.0')
        self.assertEqual(april['cl_sl_days'], '4.0')
        self.assertEqual(april['lop_days'], '2.0')
        self.assertEqual(april['lop_deduction'], '400.00')
        self.assertEqual(may['cl_sl_days'], '2.0')
        self.assertEqual(may['lop_days'], '0.0')
        self.assertEqual(may['lop_deduction'], '0.00')
        self.assertEqual(june['wfh_days'], '5.0')
        self.assertEqual(june['cl_sl_days'], '0.0')
        self.assertEqual(june['lop_days'], '0.0')
        self.assertEqual(june['lop_deduction'], '0.00')
        self.assertEqual(other_employee_data['cl_sl_days'], '3.0')
        self.assertEqual(other_employee_data['lop_days'], '1.0')
        self.assertEqual(other_employee_data['lop_deduction'], '100.00')

    def test_admin_salary_table_shows_latest_paid_date_and_uncredited_rows(self):
        SalaryStructure.objects.create(employee=self.employee, basic=6000, other_deductions=100)
        latest_paid = Payroll.objects.create(
            employee=self.employee,
            year=2026,
            month=12,
            status=Payroll.Status.PAID,
            paid_at=datetime(2026, 12, 1, 12, 30, tzinfo=datetime_timezone.utc),
        )
        Payroll.objects.create(
            employee=self.employee,
            year=2026,
            month=11,
            status=Payroll.Status.PAID,
            paid_at=datetime(2026, 11, 30, 12, 30, tzinfo=datetime_timezone.utc),
        )
        Payroll.objects.create(
            employee=self.employee,
            year=2026,
            month=10,
            status=Payroll.Status.DRAFT,
            paid_at=datetime(2026, 12, 31, 12, 30, tzinfo=datetime_timezone.utc),
        )
        other_user = User.objects.create_user(
            username='unpaid_payroll_employee',
            password='pass12345',
            first_name='Unpaid',
            last_name='Employee',
            role=User.Role.EMPLOYEE,
        )
        other_employee = Employee.objects.create(
            user=other_user,
            department=self.employee.department,
            designation=self.employee.designation,
            joined_on=date(2024, 2, 1),
        )

        self.client.force_login(self.admin_user)
        response = self.client.get(reverse('payroll_list'))

        self.assertContains(response, '<th>EMPLOYEE</th><th>SALARY CREDITED DATE</th><th>BASIC SALARY</th>')
        self.assertContains(response, '01 Dec 2026 (Tuesday)')
        self.assertContains(response, 'Not credited yet')
        self.assertContains(response, 'Not generated')
        self.assertNotContains(response, '31 Dec 2026')
        details_by_employee = {
            row['employee'].pk: row
            for row in response.context['salary_details']
        }
        self.assertEqual(details_by_employee[self.employee.pk]['credited_date'], latest_paid.paid_at)
        self.assertIsNone(details_by_employee[other_employee.pk]['credited_date'])

    def test_hr_keeps_existing_generation_flow_without_salary_edit_fields(self):
        structure = SalaryStructure.objects.create(
            employee=self.employee,
            basic=5000,
            other_deductions=50,
        )
        self.client.force_login(self.hr_user)

        response = self.client.get(reverse('payroll_create'))
        self.assertNotContains(response, 'Basic salary')
        self.assertNotContains(response, 'Other deductions')

        response = self.client.post(reverse('payroll_create'), {
            'employee': self.employee.pk,
            'basic': '9000.00',
            'other_deductions': '0.00',
            'period_date': '2025-02-01',
        })

        self.assertRedirects(response, reverse('payroll_list'))
        structure.refresh_from_db()
        payroll = Payroll.objects.get(employee=self.employee)
        self.assertEqual(structure.basic, 5000)
        self.assertEqual(structure.other_deductions, 50)
        self.assertEqual(payroll.basic, 5000)
        self.assertEqual(payroll.deductions, 50)

    def test_employee_only_sees_their_own_salary_details(self):
        SalaryStructure.objects.create(employee=self.employee, basic=5000, other_deductions=50)
        other_user = User.objects.create_user(username='other_employee', password='pass12345', role=User.Role.EMPLOYEE)
        other_employee = Employee.objects.create(
            user=other_user,
            department=self.employee.department,
            designation=self.employee.designation,
            joined_on=date(2024, 2, 1),
        )
        SalaryStructure.objects.create(employee=other_employee, basic=7000)

        self.client.force_login(self.employee.user)
        response = self.client.get(reverse('payroll_list'))

        self.assertNotContains(response, 'Saved salary details')
        self.assertNotContains(response, '5,000.00')
        self.assertNotContains(response, other_user.username)

    def test_employee_sees_salary_credit_date_after_employee_name(self):
        SalaryStructure.objects.create(employee=self.employee, basic=5000, other_deductions=50)
        earlier_paid = Payroll.objects.create(
            employee=self.employee,
            year=2024,
            month=12,
            period_date=date(2024, 12, 1),
            status=Payroll.Status.PAID,
            paid_at=datetime(2024, 12, 31, 12, 30, tzinfo=datetime_timezone.utc),
        )
        latest_paid = Payroll.objects.create(
            employee=self.employee,
            year=2025,
            month=2,
            period_date=date(2025, 2, 1),
            status=Payroll.Status.PAID,
            paid_at=datetime(2025, 2, 28, 12, 30, tzinfo=datetime_timezone.utc),
        )
        Payroll.objects.create(
            employee=self.employee,
            year=2025,
            month=3,
            period_date=date(2025, 3, 1),
            status=Payroll.Status.DRAFT,
            paid_at=datetime(2025, 3, 31, 12, 30, tzinfo=datetime_timezone.utc),
        )
        other_user = User.objects.create_user(username='other_employee', password='pass12345', role=User.Role.EMPLOYEE)
        other_employee = Employee.objects.create(
            user=other_user,
            department=self.employee.department,
            designation=self.employee.designation,
            joined_on=date(2024, 2, 1),
        )
        SalaryStructure.objects.create(employee=other_employee, basic=7000)
        Payroll.objects.create(
            employee=other_employee,
            year=2026,
            month=1,
            status=Payroll.Status.PAID,
            paid_at=datetime(2026, 1, 31, 12, 30, tzinfo=datetime_timezone.utc),
        )

        self.client.force_login(self.employee.user)
        response = self.client.get(reverse('payroll_list'))

        self.assertEqual(response.context['salary_credited_date'], latest_paid.paid_at)
        self.assertEqual(
            list(response.context['payroll_records'].values_list('pk', flat=True)),
            [latest_paid.pk, earlier_paid.pk],
        )
        self.assertContains(response, '<th>EMPLOYEE</th><th>SALARY CREDITED DATE</th><th>MONTH</th>')
        self.assertContains(response, 'SALARY CREDITED DATE')
        self.assertContains(response, '28 Feb 2025')
        self.assertNotContains(response, 'other_employee')
        self.assertNotContains(response, '31 Mar 2025')
        self.assertLess(
            response.content.decode().index('<th>EMPLOYEE</th><th>SALARY CREDITED DATE</th>'),
            response.content.decode().index('<th>MONTH</th>'),
        )
        self.assertNotContains(response, 'Saved salary details')
        self.assertNotContains(response, 'Apply')
        self.assertNotContains(response, 'Clear')

    def test_employee_without_paid_salary_sees_paid_records_empty_state(self):
        Payroll.objects.create(
            employee=self.employee,
            year=2026,
            month=12,
            status=Payroll.Status.DRAFT,
        )
        self.client.force_login(self.employee.user)
        response = self.client.get(reverse('payroll_list'))

        self.assertContains(response, 'No paid salary records available yet.')
        self.assertNotContains(response, 'Draft')

    def test_admin_credit_is_visible_in_employee_payslip_table(self):
        SalaryStructure.objects.create(employee=self.employee, basic=5000, other_deductions=50)
        payroll = Payroll.objects.create(
            employee=self.employee,
            year=2025,
            month=2,
            period_date=date(2025, 2, 1),
        )

        self.client.force_login(self.admin_user)
        response = self.client.post(reverse('payroll_mark_paid', args=[payroll.pk]))
        self.assertRedirects(response, reverse('payroll_list'))

        payroll.refresh_from_db()
        self.assertEqual(payroll.status, Payroll.Status.PAID)
        self.assertIsNotNone(payroll.paid_at)

        self.client.force_login(self.employee.user)
        response = self.client.get(reverse('payroll_list'))

        self.assertContains(response, 'SALARY CREDITED DATE')
        self.assertContains(response, payroll.paid_at.strftime('%d %b %Y'))
        self.assertContains(response, '50.00')
        self.assertNotContains(response, '<th>PAYMENT STATUS</th>')
        self.assertNotContains(response, 'status-paid')

    def test_admin_can_filter_payroll_by_month_employee_and_status(self):
        matching = Payroll.objects.create(
            employee=self.employee,
            year=2025,
            month=2,
            status=Payroll.Status.DRAFT,
        )
        Payroll.objects.create(
            employee=self.employee,
            year=2025,
            month=3,
            status=Payroll.Status.DRAFT,
        )

        other_user = User.objects.create_user(
            username='filter_payroll_other',
            first_name='Other',
            last_name='Payroll',
            role=User.Role.EMPLOYEE,
        )
        other_employee = Employee.objects.create(
            user=other_user,
            department=self.employee.department,
            designation=self.employee.designation,
        )
        Payroll.objects.create(
            employee=other_employee,
            year=2025,
            month=2,
            status=Payroll.Status.PAID,
        )

        self.client.force_login(self.admin_user)
        response = self.client.get(
            reverse('payroll_list'),
            {
                'month': '2025-02',
                'employee': self.employee.pk,
                'status': Payroll.Status.DRAFT,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context['payroll_records'].values_list('pk', flat=True)),
            [matching.pk],
        )
        filter_form = response.context['payroll_filter_form']
        self.assertEqual(filter_form['month'].value(), '2025-02')
        self.assertEqual(filter_form['employee'].value(), str(self.employee.pk))
        self.assertEqual(filter_form['status'].value(), Payroll.Status.DRAFT)
        self.assertNotIn('department', filter_form.fields)
        self.assertContains(response, 'All employees')

    def test_employee_payroll_filters_cannot_expand_record_visibility(self):
        own_record = Payroll.objects.create(
            employee=self.employee,
            year=2025,
            month=2,
            status=Payroll.Status.PAID,
            paid_at=datetime(2025, 2, 28, 12, 30, tzinfo=datetime_timezone.utc),
        )
        other_user = User.objects.create_user(
            username='filter_payroll_private',
            first_name='Private',
            last_name='Employee',
            role=User.Role.EMPLOYEE,
        )
        other_employee = Employee.objects.create(
            user=other_user,
            department=self.employee.department,
            designation=self.employee.designation,
        )
        other_record = Payroll.objects.create(
            employee=other_employee,
            year=2025,
            month=2,
            status=Payroll.Status.PAID,
            paid_at=datetime(2025, 2, 28, 12, 30, tzinfo=datetime_timezone.utc),
        )

        self.client.force_login(self.employee.user)
        response = self.client.get(
            reverse('payroll_list'),
            {
                'employee': other_employee.pk,
                'month': '1900-01',
                'status': Payroll.Status.DRAFT,
            },
        )

        self.assertEqual(
            list(response.context['payroll_records'].values_list('pk', flat=True)),
            [own_record.pk],
        )
        self.assertNotIn(
            other_record.pk,
            list(response.context['payroll_records'].values_list('pk', flat=True)),
        )
        self.assertNotContains(response, other_user.get_full_name())
        self.assertNotContains(response, 'All employees')
        self.assertNotContains(response, 'id_month')
        self.assertNotContains(response, 'id_status')
        self.assertNotContains(response, 'Apply')
        self.assertNotContains(response, 'Clear')
        self.assertQuerySetEqual(
            response.context['payroll_filter_form'].fields['employee'].queryset,
            [self.employee],
        )

    def test_payroll_page_shows_no_records_found_for_no_matches(self):
        self.client.force_login(self.admin_user)

        response = self.client.get(
            reverse('payroll_list'),
            {'month': '2025-02'},
        )

        self.assertContains(response, 'No records found.')
