from datetime import date

from django.test import TestCase
from django.utils import timezone
from django.urls import reverse

from assets.models import Asset, AssetAssignment, AssetCategory
from accounts.models import User
from departments.models import Department, Designation
from employees.models import Employee
from leaves.models import LeaveBalance, LeaveRequest, LeaveType
from payroll.models import Payroll, SalaryStructure


class PeopleOperationsTests(TestCase):
	def setUp(self):
		department = Department.objects.create(name='Test Operations', code='TSTOPS')
		designation = Designation.objects.filter(name='Software Engineer').first()
		if designation is None:
			designation = Designation.objects.create(department=department, name='Software Engineer')
		self.employee_user = User.objects.create_user(username='alex', password='pass12345', first_name='Alex', role=User.Role.EMPLOYEE)
		self.employee = Employee.objects.create(user=self.employee_user, department=department, designation=designation, joined_on=date(2024, 1, 15))
		self.other_user = User.objects.create_user(username='sam', password='pass12345', role=User.Role.EMPLOYEE)
		self.other_employee = Employee.objects.create(user=self.other_user, department=department, designation=designation, joined_on=date(2024, 2, 1))
		self.hr_user = User.objects.create_user(username='hr', password='pass12345', role=User.Role.HR)

	def test_employee_can_only_view_own_profile(self):
		self.client.force_login(self.employee_user)
		own_response = self.client.get(reverse('employee_detail', args=[self.employee.pk]))
		other_response = self.client.get(reverse('employee_detail', args=[self.other_employee.pk]))
		self.assertEqual(own_response.status_code, 200)
		self.assertEqual(other_response.status_code, 403)

	def test_employee_can_only_access_own_payroll(self):
		SalaryStructure.objects.create(employee=self.employee, basic=5000, other_deductions=300)
		Payroll.objects.create(employee=self.employee, year=2026, month=1)
		SalaryStructure.objects.create(employee=self.other_employee, basic=7000)
		Payroll.objects.create(employee=self.other_employee, year=2026, month=1)
		self.client.force_login(self.employee_user)
		response = self.client.get(reverse('payroll_list'))
		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'Alex')
		self.assertNotContains(response, 'sam')

	def test_leave_approval_counts_against_dynamic_balance_once(self):
		leave_type = LeaveType.objects.get(code='CL')
		leave = LeaveRequest.objects.create(
			employee=self.employee,
			leave_type=leave_type,
			start_date=date(2026, 12, 4),
			end_date=date(2026, 12, 4),
			duration=LeaveRequest.Duration.HALF_DAY,
			reason='Personal appointment',
		)
		self.client.force_login(self.hr_user)
		response = self.client.post(reverse('leave_review', args=[leave.pk, 'approve']))
		self.assertRedirects(response, reverse('leave_list'))
		leave.refresh_from_db()
		self.assertEqual(leave.status, LeaveRequest.Status.APPROVED)
		self.client.post(reverse('leave_review', args=[leave.pk, 'approve']))
		self.assertFalse(LeaveBalance.objects.filter(employee=self.employee, leave_type=leave_type).exists())

	def test_payroll_calculates_gross_deductions_and_net(self):
		SalaryStructure.objects.create(employee=self.employee, basic=5000, other_deductions=50)
		payroll = Payroll.objects.create(employee=self.employee, year=2026, month=2)
		self.assertEqual(payroll.gross, 5000)
		self.assertEqual(payroll.deductions, 50)
		self.assertEqual(payroll.net, 4950)

	def test_employee_cannot_export_company_reports(self):
		self.client.force_login(self.employee_user)
		response = self.client.get(reverse('export_report', args=['employees']))
		self.assertEqual(response.status_code, 403)

	def test_created_superuser_receives_admin_role(self):
		administrator = User.objects.create_superuser(username='root', password='pass12345')
		self.assertEqual(administrator.role, User.Role.ADMIN)
		self.assertTrue(administrator.is_staff)
		self.assertTrue(administrator.has_perm('auth.change_user'))

	def test_hr_dashboard_and_module_pages_render(self):
		self.client.force_login(self.hr_user)
		for route in ['dashboard', 'employee_list', 'leave_list', 'leave_calendar', 'payroll_list', 'asset_list', 'maintenance_list']:
			with self.subTest(route=route):
				self.assertEqual(self.client.get(reverse(route)).status_code, 200)
		self.assertRedirects(
			self.client.get(reverse('assignment_list')),
			reverse('maintenance_list'),
		)

	def test_dashboard_counts_assigned_and_available_assets(self):
		category = AssetCategory.objects.create(name='Hardware')
		assigned_asset = Asset.objects.create(name='Assigned laptop', category=category)
		Asset.objects.create(name='Available monitor', category=category)
		AssetAssignment.objects.create(asset=assigned_asset, employee=self.employee, assigned_by=self.hr_user)

		self.client.force_login(self.hr_user)
		response = self.client.get(reverse('dashboard'))

		self.assertEqual(response.context['assigned_assets'], 1)
		self.assertEqual(response.context['available_assets'], 1)

	def test_dashboard_formats_pay_and_employee_counts_clearly(self):
		today = timezone.localdate()
		self.other_employee.status = Employee.Status.INACTIVE
		self.other_employee.save(update_fields=['status'])
		Payroll.objects.create(
			employee=self.employee,
			year=today.year,
			month=today.month,
			net=71300,
		)
		self.client.force_login(self.hr_user)

		response = self.client.get(reverse('dashboard'))

		self.assertContains(response, '2 employees, 1 active')
		self.assertContains(response, '₹71,300.00')

	def test_dashboard_highlights_pending_leave_requests_until_reviewed(self):
		leave = LeaveRequest.objects.create(
			employee=self.employee,
			leave_type=LeaveType.objects.get(code='CL'),
			start_date=timezone.localdate(),
			end_date=timezone.localdate(),
			reason='Personal appointment',
		)
		self.client.force_login(self.hr_user)

		response = self.client.get(reverse('dashboard'))

		self.assertEqual(response.context['pending_leaves'], 1)
		self.assertEqual(list(response.context['pending_leave_requests']), [leave])
		self.assertContains(response, '1 leave request awaiting your approval')
		self.assertContains(response, 'class="pending-leave-row"')
		self.assertContains(response, reverse('leave_list'))

		leave.status = LeaveRequest.Status.APPROVED
		leave.save(update_fields=['status'])
		response = self.client.get(reverse('dashboard'))

		self.assertEqual(response.context['pending_leaves'], 0)
		self.assertNotContains(response, 'pending-leave-row')
		self.assertNotContains(response, 'awaiting your approval')

		self.client.force_login(self.employee_user)
		response = self.client.get(reverse('dashboard'))
		self.assertNotContains(response, 'awaiting your approval')

	def test_employee_can_update_only_permitted_profile_fields(self):
		self.client.force_login(self.employee_user)
		dashboard_response = self.client.get(reverse('dashboard'))
		edit_response = self.client.get(reverse('employee_profile_update'))
		self.assertEqual(edit_response.status_code, 200)
		profile_url = reverse('employee_detail', args=[self.employee.pk])
		self.assertContains(edit_response, f'href="{profile_url}"')
		self.assertEqual(self.client.get(profile_url).status_code, 200)
		edit_response = self.client.post(reverse('employee_profile_update'), {
			'email': 'alex@example.com',
			'phone': '555-0123',
			'address': '12 Main Street',
			'emergency_contact': 'Morgan 555-0111',
		})
		self.assertEqual(dashboard_response.status_code, 200)
		self.assertRedirects(edit_response, reverse('employee_detail', args=[self.employee.pk]))
		self.employee.refresh_from_db()
		self.assertEqual(self.employee.phone, '555-0123')
		self.assertEqual(self.employee.user.email, 'alex@example.com')

	def test_employee_leave_page_displays_monthly_balances_without_creating_rows(self):
		self.client.force_login(self.employee_user)
		response = self.client.get(reverse('leave_list'))
		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'Casual Leave')
		self.assertContains(response, 'Sick Leave')
		self.assertContains(response, 'Work From Home')
		self.assertFalse(LeaveBalance.objects.filter(employee=self.employee).exists())
