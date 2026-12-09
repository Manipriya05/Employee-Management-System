from datetime import date

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from departments.models import Department, Designation
from employees.models import Employee
from payroll.models import Payroll, SalaryStructure
from .forms import LeaveRequestForm
from .models import LeaveBalance, LeaveRequest, LeaveType
from .services import balances_for_year
from .utils import leave_request_fits, leave_summary


class LeaveRequestFormTests(TestCase):
    def test_only_monthly_leave_types_are_available(self):
        earned_leave, _ = LeaveType.objects.get_or_create(
            code='EL',
            defaults={'name': 'Earned Leave', 'annual_days': 15},
        )

        available_types = LeaveRequestForm().fields['leave_type'].queryset

        self.assertEqual(
            set(available_types.values_list('code', flat=True)),
            {'CL', 'SL', 'WFH'},
        )
        self.assertNotIn(earned_leave, available_types)


class MonthlyLeaveBalanceTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(username='leave-balance-test')
        department, _ = Department.objects.get_or_create(
            code='LVTEST',
            defaults={'name': 'Leave Test'},
        )
        designation, _ = Designation.objects.get_or_create(
            name='Software Developer',
            defaults={'department': department},
        )
        self.employee = Employee.objects.create(
            user=user,
            employee_id='EMP99999',
            department=department,
            designation=designation,
            joined_on=date(2026, 12, 1),
        )
        self.casual_leave = LeaveType.objects.get(code='CL')
        self.sick_leave = LeaveType.objects.get(code='SL')
        self.wfh = LeaveType.objects.get(code='WFH')

    def create_request(self, leave_type, status, start, end=None, duration=None):
        return LeaveRequest.objects.create(
            employee=self.employee,
            leave_type=leave_type,
            start_date=start,
            end_date=end or start,
            duration=duration,
            reason='Test leave',
            status=status,
        )

    def test_accrual_starts_in_december_and_carries_into_january(self):
        december = leave_summary(self.employee, self.casual_leave, today=date(2026, 12, 31))
        self.assertEqual(december, {'total': 0.5, 'left': 0.5})

        self.create_request(
            self.casual_leave,
            LeaveRequest.Status.PENDING,
            date(2026, 12, 15),
        )
        january = leave_summary(self.employee, self.casual_leave, today=date(2027, 1, 31))
        self.assertEqual(january, {'total': 1.0, 'left': 0.0})

    def test_joining_month_controls_accrual_start(self):
        self.employee.joined_on = date(2027, 2, 18)
        self.employee.save(update_fields=['joined_on'])

        summary = leave_summary(self.employee, self.sick_leave, today=date(2027, 3, 10))

        self.assertEqual(summary, {'total': 1.0, 'left': 1.0})

    def test_old_requests_do_not_reduce_new_balance(self):
        self.create_request(
            self.casual_leave,
            LeaveRequest.Status.APPROVED,
            date(2026, 11, 30),
        )

        summary = leave_summary(self.employee, self.casual_leave, today=date(2026, 12, 31))

        self.assertEqual(summary, {'total': 0.5, 'left': 0.5})

    def test_half_day_is_valid_for_one_date_and_counts_as_half(self):
        form = LeaveRequestForm(
            {
                'leave_type': self.casual_leave.pk,
                'start_date': '2026-12-10',
                'end_date': '2026-12-10',
                'duration': LeaveRequest.Duration.HALF_DAY,
                'reason': 'Appointment',
            },
            employee=self.employee,
        )

        self.assertTrue(form.is_valid(), form.errors)
        leave = form.save(commit=False)
        leave.employee = self.employee
        self.assertEqual(leave.days, 0.5)

    def test_half_day_cannot_span_multiple_dates(self):
        form = LeaveRequestForm(
            {
                'leave_type': self.casual_leave.pk,
                'start_date': '2026-12-10',
                'end_date': '2026-12-11',
                'duration': LeaveRequest.Duration.HALF_DAY,
                'reason': 'Appointment',
            },
            employee=self.employee,
        )

        self.assertFalse(form.is_valid())
        self.assertIn('Half-day leave can only be requested for a single date.', form.errors['end_date'])

    def test_pending_requests_cannot_exceed_carry_forward_balance(self):
        self.create_request(
            self.casual_leave,
            LeaveRequest.Status.PENDING,
            date(2026, 12, 15),
            duration=LeaveRequest.Duration.HALF_DAY,
        )
        form = LeaveRequestForm(
            {
                'leave_type': self.casual_leave.pk,
                'start_date': '2027-01-15',
                'end_date': '2027-01-15',
                'duration': LeaveRequest.Duration.FULL_DAY,
                'reason': 'Test leave',
            },
            employee=self.employee,
        )

        self.assertFalse(form.is_valid())
        self.assertIn('January 2027', form.errors['end_date'][0])
        self.assertIn('0.5 day(s) available', form.errors['end_date'][0])

    def test_earlier_request_respects_later_pending_reservations(self):
        self.create_request(
            self.wfh,
            LeaveRequest.Status.PENDING,
            date(2027, 2, 1),
            end=date(2027, 2, 3),
        )

        fits, available, month = leave_request_fits(
            self.employee,
            self.wfh,
            date(2027, 1, 15),
            date(2027, 1, 15),
            LeaveRequest.Duration.FULL_DAY,
        )

        self.assertFalse(fits)
        self.assertEqual(available, 0)
        self.assertEqual(month, date(2027, 2, 1))

    def test_rejected_and_cancelled_requests_restore_balance(self):
        leave = self.create_request(
            self.casual_leave,
            LeaveRequest.Status.PENDING,
            date(2026, 12, 15),
        )
        self.assertEqual(
            leave_summary(self.employee, self.casual_leave, today=date(2026, 12, 31))['left'],
            0.0,
        )

        leave.status = LeaveRequest.Status.REJECTED
        leave.save(update_fields=['status'])
        self.assertEqual(
            leave_summary(self.employee, self.casual_leave, today=date(2026, 12, 31))['left'],
            0.5,
        )

        leave.status = LeaveRequest.Status.CANCELLED
        leave.save(update_fields=['status'])
        self.assertEqual(
            leave_summary(self.employee, self.casual_leave, today=date(2026, 12, 31))['left'],
            0.5,
        )

    def test_all_three_monthly_balances_are_displayed_without_writing_fixed_rows(self):
        balances = balances_for_year(self.employee, 2026, today=date(2026, 12, 31))

        self.assertEqual({row['leave_type'].code for row in balances}, {'CL', 'SL', 'WFH'})
        self.assertEqual(
            {row['leave_type'].code: row['total_days'] for row in balances},
            {'CL': 0.5, 'SL': 0.5, 'WFH': 1.0},
        )
        self.assertFalse(LeaveBalance.objects.filter(employee=self.employee).exists())

    def test_wfh_appears_as_wfh_in_calendar(self):
        self.create_request(
            self.wfh,
            LeaveRequest.Status.APPROVED,
            date(2026, 12, 10),
        )
        self.client.force_login(self.employee.user)

        response = self.client.get(reverse('leave_calendar'), {'year': 2026, 'month': 12})

        self.assertContains(response, 'WFH')

    def test_wfh_does_not_deduct_salary(self):
        SalaryStructure.objects.create(employee=self.employee, basic=5000)
        payroll = Payroll.objects.create(employee=self.employee, year=2026, month=12)
        self.create_request(
            self.wfh,
            LeaveRequest.Status.APPROVED,
            date(2026, 12, 10),
        )

        payroll.refresh_from_db()

        self.assertEqual(payroll.gross, 5000)
        self.assertEqual(payroll.deductions, 0)
        self.assertEqual(payroll.net, 5000)

    def test_employee_can_cancel_pending_request_without_deleting_it(self):
        leave = self.create_request(
            self.casual_leave,
            LeaveRequest.Status.PENDING,
            date(2026, 12, 15),
        )
        self.client.force_login(self.employee.user)

        response = self.client.post(reverse('leave_delete', args=[leave.pk]))

        self.assertRedirects(response, reverse('leave_list'))
        leave.refresh_from_db()
        self.assertEqual(leave.status, LeaveRequest.Status.CANCELLED)
        self.assertEqual(
            leave_summary(self.employee, self.casual_leave, today=date(2026, 12, 31))['left'],
            0.5,
        )

    def test_employee_can_apply_and_hr_can_reject_leave_request(self):
        self.client.force_login(self.employee.user)
        response = self.client.post(reverse('leave_apply'), {
            'leave_type': self.casual_leave.pk,
            'start_date': '2026-12-10',
            'end_date': '2026-12-10',
            'duration': LeaveRequest.Duration.HALF_DAY,
            'reason': 'Medical appointment',
        })

        self.assertEqual(response.status_code, 302)
        leave = LeaveRequest.objects.get(employee=self.employee)
        self.assertEqual(leave.status, LeaveRequest.Status.PENDING)

        hr = User.objects.create_user(username='leave.reviewer', role=User.Role.HR)
        self.client.force_login(hr)
        response = self.client.post(
            reverse('leave_review', args=[leave.pk, 'reject'])
        )

        self.assertRedirects(response, reverse('leave_list'))
        leave.refresh_from_db()
        self.assertEqual(leave.status, LeaveRequest.Status.REJECTED)
        self.assertEqual(leave.reviewer, hr)
