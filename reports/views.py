import csv

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import CharField, F, Q, Value
from django.db.models.functions import Concat
from django.http import Http404, HttpResponse
from django.shortcuts import render

from accounts.models import User
from assets.models import Asset, AssetAssignment
from employees.models import Employee
from leaves.models import LeaveRequest
from payroll.models import Payroll
from .utils import write_csv_row


def _filter_employee_name(queryset, query, user_path):
	if not query:
		return queryset
	return queryset.annotate(
		_report_employee_name=Concat(
			F(f'{user_path}__first_name'),
			Value(' '),
			F(f'{user_path}__last_name'),
			output_field=CharField(),
		),
	).filter(
		Q(_report_employee_name__icontains=query)
		| Q(**{f'{user_path}__username__icontains': query})
	)


@login_required
def employee_list_report(request):
	if not request.user.is_admin_or_hr:
		raise PermissionDenied
	return render(request, 'reports/employee_list.html', {
		'employees': Employee.objects.select_related(
			'user', 'department', 'designation',
		),
		'query': request.GET.get('q', ''),
	})


@login_required
def leave_request_report(request):
	if not request.user.is_admin_or_hr:
		raise PermissionDenied
	return render(request, 'reports/leave_request_list.html', {
		'leave_requests': LeaveRequest.objects.select_related(
			'employee__user', 'leave_type',
		),
		'query': request.GET.get('q', ''),
	})


@login_required
def export_report(request, report_type, record_id=None):
	if record_id is not None and report_type not in {'employees', 'leaves'}:
		raise Http404
	is_admin = (
		request.user.is_superuser or request.user.role == User.Role.ADMIN
	)
	if (record_id is not None or report_type in {'employees', 'leaves'}) and not is_admin:
		raise PermissionDenied
	if not is_admin and not request.user.is_admin_or_hr:
		raise PermissionDenied
	query = request.GET.get('q', '').strip()
	response = HttpResponse(content_type='text/csv; charset=utf-8')
	response['Content-Disposition'] = f'attachment; filename="{report_type}-report.csv"'
	writer = csv.writer(response)
	if report_type == 'employees':
		write_csv_row(writer, ['Employee ID', 'Name', 'Email', 'Department', 'Designation', 'Status', 'Joining date'])
		employees = Employee.objects.select_related('user', 'department', 'designation')
		if record_id is not None:
			employees = employees.filter(pk=record_id)
		else:
			employees = _filter_employee_name(employees, query, 'user')
		if record_id is not None:
			employee = employees.first()
			if employee is None:
				raise Http404
			response['Content-Disposition'] = (
				f'attachment; filename="employee_{employee.employee_id}.csv"'
			)
			employees = [employee]
		for employee in employees:
			write_csv_row(writer, [employee.employee_id, employee.user.get_full_name(), employee.user.email, employee.department.name, employee.designation.name, employee.get_status_display(), employee.joined_on])
	elif report_type == 'leaves':
		write_csv_row(writer, ['Employee ID', 'Employee', 'Type', 'Start', 'End', 'Days', 'Status'])
		leave_requests = LeaveRequest.objects.select_related('employee__user', 'leave_type')
		if record_id is not None:
			leave_requests = leave_requests.filter(pk=record_id)
		else:
			leave_requests = _filter_employee_name(
				leave_requests,
				query,
				'employee__user',
			)
		if record_id is not None:
			leave = leave_requests.first()
			if leave is None:
				raise Http404
			response['Content-Disposition'] = (
				f'attachment; filename="leave_request_{leave.pk:03}.csv"'
			)
			leave_requests = [leave]
		for leave in leave_requests:
			write_csv_row(writer, [leave.employee.employee_id, leave.employee.user.get_full_name(), leave.leave_type.name, leave.start_date, leave.end_date, leave.days, leave.get_status_display()])
	elif report_type == 'payroll':
		write_csv_row(writer, ['Employee ID', 'Employee', 'Year', 'Month', 'Gross', 'Deductions', 'Net', 'Status'])
		for payroll in Payroll.objects.select_related('employee__user'):
			write_csv_row(writer, [payroll.employee.employee_id, payroll.employee.user.get_full_name(), payroll.year, payroll.month, payroll.gross, payroll.deductions, payroll.net, payroll.get_status_display()])
	elif report_type == 'assets':
		write_csv_row(writer, ['Asset ID', 'Asset', 'Category', 'Employee ID', 'Employee', 'Handover date', 'Returned'])
		for assignment in AssetAssignment.objects.select_related('asset__category', 'employee__user'):
			write_csv_row(writer, [
				assignment.asset.asset_id,
				assignment.asset.name,
				assignment.asset.category.name,
				assignment.employee.employee_id,
				assignment.employee.user.get_full_name(),
				assignment.handover_date or assignment.assigned_at.date(),
				assignment.returned_at or '',
			])
	elif report_type == 'available-assets':
		write_csv_row(writer, ['Asset ID', 'Asset', 'Category', 'Condition'])
		available = Asset.objects.filter(condition__in=[Asset.Condition.NEW, Asset.Condition.GOOD, Asset.Condition.FAIR]).exclude(assignments__returned_at__isnull=True).distinct()
		for asset in available.select_related('category'):
			write_csv_row(writer, [asset.asset_id, asset.name, asset.category.name, asset.get_condition_display()])
	else:
		raise PermissionDenied
	return response
