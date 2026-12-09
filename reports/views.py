import csv

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse

from accounts.models import User
from assets.models import Asset, AssetAssignment
from employees.models import Employee
from leaves.models import LeaveRequest
from payroll.models import Payroll
from .utils import write_csv_row


@login_required
def export_report(request, report_type):
	if not request.user.is_admin_or_hr:
		raise PermissionDenied
	response = HttpResponse(content_type='text/csv; charset=utf-8')
	response['Content-Disposition'] = f'attachment; filename="{report_type}-report.csv"'
	writer = csv.writer(response)
	if report_type == 'employees':
		write_csv_row(writer, ['Employee ID', 'Name', 'Email', 'Department', 'Designation', 'Status', 'Joining date'])
		for employee in Employee.objects.select_related('user', 'department', 'designation'):
			write_csv_row(writer, [employee.employee_id, employee.user.get_full_name(), employee.user.email, employee.department.name, employee.designation.name, employee.get_status_display(), employee.joined_on])
	elif report_type == 'leaves':
		write_csv_row(writer, ['Employee ID', 'Employee', 'Type', 'Start', 'End', 'Days', 'Status'])
		for leave in LeaveRequest.objects.select_related('employee__user', 'leave_type'):
			write_csv_row(writer, [leave.employee.employee_id, leave.employee.user.get_full_name(), leave.leave_type.name, leave.start_date, leave.end_date, leave.days, leave.get_status_display()])
	elif report_type == 'payroll':
		write_csv_row(writer, ['Employee ID', 'Employee', 'Year', 'Month', 'Gross', 'Deductions', 'Net', 'Status'])
		for payroll in Payroll.objects.select_related('employee__user'):
			write_csv_row(writer, [payroll.employee.employee_id, payroll.employee.user.get_full_name(), payroll.year, payroll.month, payroll.gross, payroll.deductions, payroll.net, payroll.get_status_display()])
	elif report_type == 'assets':
		write_csv_row(writer, ['Asset ID', 'Asset', 'Employee ID', 'Employee', 'Assigned', 'Returned'])
		for assignment in AssetAssignment.objects.select_related('asset', 'employee__user'):
			write_csv_row(writer, [assignment.asset.asset_id, assignment.asset.name, assignment.employee.employee_id, assignment.employee.user.get_full_name(), assignment.assigned_at, assignment.returned_at or ''])
	elif report_type == 'departments':
		write_csv_row(writer, ['Department', 'Code', 'Employee ID', 'Employee', 'Designation', 'Status'])
		for employee in Employee.objects.select_related('department', 'designation', 'user').order_by('department__name', 'employee_id'):
			write_csv_row(writer, [employee.department.name, employee.department.code, employee.employee_id, employee.user.get_full_name(), employee.designation.name, employee.get_status_display()])
	elif report_type == 'available-assets':
		write_csv_row(writer, ['Asset ID', 'Asset', 'Category', 'Condition', 'Purchase date', 'Purchase cost'])
		available = Asset.objects.filter(condition__in=[Asset.Condition.NEW, Asset.Condition.GOOD, Asset.Condition.FAIR]).exclude(assignments__returned_at__isnull=True).distinct()
		for asset in available.select_related('category'):
			write_csv_row(writer, [asset.asset_id, asset.name, asset.category.name, asset.get_condition_display(), asset.purchase_date or '', asset.purchase_cost])
	else:
		raise PermissionDenied
	return response
