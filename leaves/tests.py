from datetime import date
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from departments.models import Department, Designation
from employees.models import Employee
from payroll.models import Payroll, SalaryStructure
from .forms import LeaveRequestForm
from .models import LeaveBalance, LeaveRequest, LeaveType
from .services import balances_for_year, monthly_leave_summaries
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

    def test_leave_type_choices_show_standard_durations(self):
        form = LeaveRequestForm()
        leave_types = {
            leave_type.code: leave_type
            for leave_type in form.fields['leave_type'].queryset
        }

        self.assertIn('standard 0.5 day', form.fields['leave_type'].label_from_instance(leave_types['CL']))
        self.assertIn('standard 0.5 day', form.fields['leave_type'].label_from_instance(leave_types['SL']))
        self.assertIn('standard 1 day', form.fields['leave_type'].label_from_instance(leave_types['WFH']))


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

    def test_combined_allowance_resets_each_month_and_counts_approved_only(self):
        self.create_request(
            self.casual_leave,
            LeaveRequest.Status.APPROVED,
            date(2027, 1, 5),
            end=date(2027, 1, 6),
        )
        self.create_request(
            self.sick_leave,
            LeaveRequest.Status.PENDING,
            date(2027, 1, 7),
        )
        self.create_request(
            self.wfh,
            LeaveRequest.Status.APPROVED,
            date(2027, 1, 8),
            end=date(2027, 1, 9),
        )
        self.create_request(
            self.sick_leave,
            LeaveRequest.Status.APPROVED,
            date(2027, 2, 1),
            duration=LeaveRequest.Duration.HALF_DAY,
        )

        january = monthly_leave_summaries(2027, 1)[0]
        february = monthly_leave_summaries(2027, 2)[0]

        self.assertEqual(january['cl_days'], 2)
        self.assertEqual(january['sl_days'], 0)
        self.assertEqual(january['cl_sl_days'], 2)
        self.assertEqual(january['wfh_days'], 2)
        self.assertEqual(january['remaining_days'], 0)
        self.assertEqual(january['lop_days'], 0)
        self.assertEqual(february['cl_sl_days'], 0.5)
        self.assertEqual(february['remaining_days'], 1.5)
        self.assertEqual(february['lop_days'], 0)

    def test_monthly_summary_reflects_approved_leave_edits_and_cancellation(self):
        leave = self.create_request(
            self.casual_leave,
            LeaveRequest.Status.APPROVED,
            date(2027, 1, 5),
            end=date(2027, 1, 7),
        )

        self.assertEqual(monthly_leave_summaries(2027, 1)[0]['lop_days'], 1)

        leave.end_date = date(2027, 1, 5)
        leave.save(update_fields=['end_date'])
        summary = monthly_leave_summaries(2027, 1)[0]
        self.assertEqual(summary['cl_days'], 1)
        self.assertEqual(summary['lop_days'], 0)

        leave.status = LeaveRequest.Status.CANCELLED
        leave.save(update_fields=['status'])
        self.assertEqual(monthly_leave_summaries(2027, 1)[0]['cl_days'], 0)

    def test_joining_month_controls_accrual_start(self):
        self.employee.joined_on = date(2027, 2, 18)
        self.employee.save(update_fields=['joined_on'])

        summary = leave_summary(self.employee, self.sick_leave, today=date(2027, 3, 10))

        self.assertEqual(summary, {'total': 2.0, 'left': 2.0})

    def test_old_requests_do_not_reduce_new_balance(self):
        self.create_request(
            self.casual_leave,
            LeaveRequest.Status.APPROVED,
            date(2026, 11, 30),
        )

        summary = leave_summary(self.employee, self.casual_leave, today=date(2026, 12, 31))

        self.assertEqual(summary, {'total': 2.0, 'left': 2.0})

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

    def test_pending_cl_does_not_count_toward_monthly_summary(self):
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

        self.assertTrue(form.is_valid(), form.errors)
        summary = leave_summary(
            self.employee,
            self.casual_leave,
            today=date(2026, 12, 31),
        )
        self.assertEqual(summary, {'total': 2.0, 'left': 2.0})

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
            2.0,
        )

        leave.status = LeaveRequest.Status.REJECTED
        leave.save(update_fields=['status'])
        self.assertEqual(
            leave_summary(self.employee, self.casual_leave, today=date(2026, 12, 31))['left'],
            2.0,
        )

        leave.status = LeaveRequest.Status.CANCELLED
        leave.save(update_fields=['status'])
        self.assertEqual(
            leave_summary(self.employee, self.casual_leave, today=date(2026, 12, 31))['left'],
            2.0,
        )
        leave.status = LeaveRequest.Status.APPROVED
        leave.save(update_fields=['status'])
        self.assertEqual(
            leave_summary(self.employee, self.casual_leave, today=date(2026, 12, 31))['left'],
            1.0,
        )

    def test_combined_monthly_balances_are_displayed_without_writing_fixed_rows(self):
        balances = balances_for_year(self.employee, 2026, today=date(2026, 12, 31))

        self.assertEqual({row['name'] for row in balances}, {'CL + SL', 'Work From Home'})
        self.assertEqual(
            {row['name']: row['total_days'] for row in balances},
            {'CL + SL': 2.0, 'Work From Home': 1.0},
        )
        self.assertFalse(LeaveBalance.objects.filter(employee=self.employee).exists())

    def test_employee_leave_balance_cards_split_cl_and_sl(self):
        self.client.force_login(self.employee.user)

        with patch('leaves.views.timezone.localdate', return_value=date(2026, 12, 31)):
            response = self.client.get(reverse('leave_list'))

        self.assertContains(response, 'Casual Leave (CL)')
        self.assertContains(response, 'Sick Leave (SL)')
        self.assertContains(response, '<small>of 0.5 days left</small>', count=2, html=True)
        self.assertContains(response, 'Work From Home')
        self.assertContains(response, '<strong>1.0</strong>', html=True)
        self.assertNotContains(response, 'CL + SL')

    def test_admin_can_filter_employee_summary_by_month(self):
        self.create_request(
            self.casual_leave,
            LeaveRequest.Status.APPROVED,
            date(2027, 1, 5),
        )
        admin = User.objects.create_user(
            username='leave-summary-admin',
            role=User.Role.ADMIN,
        )
        self.client.force_login(admin)

        response = self.client.get(
            reverse('profile'),
            {'section': 'leaves', 'month': '2027-01'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['leave_summary_month'], date(2027, 1, 1))
        summary = response.context['leave_summaries'][0]
        self.assertEqual(summary['employee'], self.employee)
        self.assertEqual(summary['cl_days'], 1)
        self.assertEqual(summary['remaining_days'], 1)
        self.assertContains(response, 'LOP DAYS')

    def test_admin_leave_requests_page_includes_searchable_request_fields(self):
        leave = self.create_request(
            self.casual_leave,
            LeaveRequest.Status.REJECTED,
            date(2026, 12, 10),
        )
        leave.reason = 'Medical appointment'
        leave.save(update_fields=['reason'])
        admin = User.objects.create_user(
            username='leave-search-admin',
            role=User.Role.ADMIN,
        )
        self.client.force_login(admin)

        response = self.client.get(reverse('leave_list'))

        self.assertContains(response, 'Search leave requests')
        self.assertContains(response, 'Clear search')
        self.assertContains(response, 'data-leave-search-row')
        self.assertContains(response, 'EMP99999')
        self.assertContains(response, self.casual_leave.name)
        self.assertContains(response, 'Medical appointment')
        self.assertContains(response, 'REJECTED')
        self.assertContains(response, 'leaveRequestSearchNoMatch')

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
        self.create_request(
            self.wfh,
            LeaveRequest.Status.APPROVED,
            date(2026, 12, 10),
        )
        payroll = Payroll.objects.create(employee=self.employee, year=2026, month=12)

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
            2.0,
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

    def test_employee_can_apply_and_admin_can_approve_leave_beyond_allowance(self):
        self.client.force_login(self.employee.user)
        requests = (
            (self.casual_leave, '2026-12-10', '2026-12-12'),
            (self.wfh, '2026-12-14', '2026-12-18'),
        )
        for leave_type, start_date, end_date in requests:
            response = self.client.post(reverse('leave_apply'), {
                'leave_type': leave_type.pk,
                'start_date': start_date,
                'end_date': end_date,
                'duration': LeaveRequest.Duration.FULL_DAY,
                'reason': 'Extended leave request',
            })
            self.assertRedirects(response, reverse('leave_list'))

        self.assertEqual(LeaveRequest.objects.filter(employee=self.employee).count(), 2)
        admin = User.objects.create_user(username='leave.approver', role=User.Role.ADMIN)
        self.client.force_login(admin)
        for leave in LeaveRequest.objects.filter(employee=self.employee):
            response = self.client.post(reverse('leave_review', args=[leave.pk, 'approve']))
            self.assertRedirects(response, reverse('leave_list'))

        self.assertEqual(
            list(
                LeaveRequest.objects.filter(employee=self.employee)
                .values_list('status', flat=True)
            ),
            [LeaveRequest.Status.APPROVED, LeaveRequest.Status.APPROVED],
        )
        summary = monthly_leave_summaries(2026, 12)[0]
        self.assertEqual(summary['cl_sl_days'], 3)
        self.assertEqual(summary['wfh_days'], 5)
        self.assertEqual(summary['allowed_days'], 2)
        self.assertEqual(summary['lop_days'], 1)
