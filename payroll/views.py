import csv
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Max, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.permissions import role_required
from dashboard.utils import log_activity
from employees.models import Employee
from leaves.utils import MONTHLY_CL_SL_ALLOWANCE, approved_monthly_leave_totals
from .forms import PayrollFilterForm, PayrollForm, SalaryStructureForm
from .models import Payroll, Payslip, SalaryStructure
from reports.utils import write_csv_row


@login_required
def payroll_list(request):
	records = Payroll.objects.select_related('employee__user')
	salary_structures = SalaryStructure.objects.select_related('employee__user')
	is_admin = request.user.is_superuser or request.user.role == User.Role.ADMIN
	filter_form = PayrollFilterForm(request.GET, user=request.user)
	salary_details = None
	employee_salary = None
	salary_credited_date = None
	query = request.GET.get('q', '').strip() if is_admin else ''
	if is_admin:
		employees = Employee.objects.select_related('user')
		for term in query.split():
			employees = employees.filter(
				Q(employee_id__icontains=term)
				| Q(user__first_name__icontains=term)
				| Q(user__last_name__icontains=term)
				| Q(user__username__icontains=term)
			)
		structures_by_employee = {
			structure.employee_id: structure
			for structure in salary_structures
		}
		credited_dates_by_employee = dict(
			Payroll.objects.filter(
				status=Payroll.Status.PAID,
				paid_at__isnull=False,
			)
			.values('employee_id')
			.annotate(latest_paid_at=Max('paid_at'))
			.values_list('employee_id', 'latest_paid_at')
		)
		salary_details = [
			{
				'employee': employee,
				'structure': structures_by_employee.get(employee.pk),
				'credited_date': credited_dates_by_employee.get(employee.pk),
			}
			for employee in employees
		]
		if query:
			records = records.filter(employee_id__in=employees.values('pk'))
	if not request.user.is_admin_or_hr:
		records = records.filter(
			employee__user=request.user,
			status=Payroll.Status.PAID,
			paid_at__isnull=False,
		)
		salary_structures = salary_structures.filter(employee__user=request.user)
		employee = Employee.objects.filter(user=request.user).select_related('user').first()
		if employee:
			employee_salary = {
				'employee': employee,
				'structure': salary_structures.filter(employee_id=employee.pk).first(),
			}
		salary_credited_date = records.filter(
			status=Payroll.Status.PAID,
			paid_at__isnull=False,
		).order_by('-paid_at').values_list('paid_at', flat=True).first()
	if request.user.is_admin_or_hr and filter_form.is_valid():
		month = filter_form.cleaned_data['month']
		employee = filter_form.cleaned_data['employee']
		status = filter_form.cleaned_data['status']
		if month:
			records = records.filter(year=month.year, month=month.month)
		if employee:
			records = records.filter(employee=employee)
		if status:
			records = records.filter(status=status)
	return render(request, 'payroll/list.html', {
		'payroll_records': records,
		'payroll_filter_form': filter_form,
		'salary_structures': salary_structures,
		'salary_details': salary_details,
		'employee_salary': employee_salary,
		'salary_credited_date': salary_credited_date,
		'is_admin': is_admin,
		'query': query,
	})


@role_required(User.Role.ADMIN, User.Role.HR)
def payroll_create(request):
	is_admin = request.user.is_superuser or request.user.role == User.Role.ADMIN
	form = PayrollForm(request.POST or None, include_salary_fields=is_admin)
	if form.is_valid():
		with transaction.atomic():
			payroll = form.save()
			log_activity(request.user, 'Generated salary', payroll)
		messages.success(request, 'Monthly salary record generated from the saved salary details.')
		return redirect('payroll_list')
	return render(request, 'shared/form.html', {
		'form': form,
		'title': 'Generate monthly salary',
		'cancel_url': 'payroll_list',
		'payroll_preview_url': reverse('payroll_preview'),
	})


@role_required(User.Role.ADMIN, User.Role.HR)
def payroll_preview(request):
	try:
		employee_id = int(request.GET.get('employee', ''))
		year, month = map(int, request.GET.get('period_date', '').split('-'))
		date(year, month, 1)
	except (TypeError, ValueError):
		return JsonResponse({'error': 'Select an employee and a valid salary month.'}, status=400)

	employee = get_object_or_404(Employee.objects.select_related('user'), pk=employee_id)
	totals = approved_monthly_leave_totals([employee.pk], year, month)[employee.pk]
	cl_sl_days = totals['CL'] + totals['SL']
	lop_days = max(Decimal('0'), cl_sl_days - MONTHLY_CL_SL_ALLOWANCE)
	try:
		structure = employee.salary_structure
	except SalaryStructure.DoesNotExist:
		basic = None
		other_deductions = Decimal('0.00')
	else:
		basic = structure.basic
		other_deductions = structure.other_deductions
	lop_deduction = (
		(basic / Decimal('30') * lop_days).quantize(
			Decimal('0.01'),
			rounding=ROUND_HALF_UP,
		)
		if basic is not None
		else Decimal('0.00')
	)
	return JsonResponse({
		'basic': str(basic) if basic is not None else None,
		'other_deductions': str(other_deductions),
		'cl_days': format(totals['CL'].quantize(Decimal('0.1')), 'f'),
		'sl_days': format(totals['SL'].quantize(Decimal('0.1')), 'f'),
		'cl_sl_days': format(cl_sl_days.quantize(Decimal('0.1')), 'f'),
		'wfh_days': format(totals['WFH'].quantize(Decimal('0.1')), 'f'),
		'allowed_days': format(MONTHLY_CL_SL_ALLOWANCE, 'f'),
		'lop_days': format(lop_days.quantize(Decimal('0.1')), 'f'),
		'lop_deduction': str(lop_deduction),
	})


@role_required(User.Role.ADMIN, User.Role.HR)
def salary_structure(request):
	is_admin = request.user.is_superuser or request.user.role == User.Role.ADMIN
	if is_admin:
		if request.method != 'GET':
			raise PermissionDenied
		return render(request, 'payroll/salary_details.html', {
			'payroll_records': Payroll.objects.select_related('employee__user'),
		})

	employee_id = request.GET.get('employee')
	instance = None
	if employee_id:
		instance = get_object_or_404(Employee, pk=employee_id)
		instance = getattr(instance, 'salary_structure', None)
	form = SalaryStructureForm(request.POST or None, instance=instance)
	if form.is_valid():
		structure = form.save()
		messages.success(request, 'Salary details saved.')
		return redirect('payroll_list')
	return render(request, 'shared/form.html', {'form': form, 'title': 'Salary details', 'cancel_url': 'payroll_list'})


@role_required(User.Role.ADMIN, User.Role.HR)
def payroll_mark_paid(request, pk):
	if request.method != 'POST':
		raise PermissionDenied
	payroll = get_object_or_404(Payroll, pk=pk)
	payroll.status = Payroll.Status.PAID
	payroll.paid_at = timezone.now()
	payroll.save(update_fields=['status', 'paid_at'])
	log_activity(request.user, 'Marked salary paid', payroll)
	messages.success(request, 'Salary payment marked as paid.')
	return redirect('payroll_list')


@login_required
def payslip_download(request, pk):
	payroll = get_object_or_404(Payroll.objects.select_related('employee__user'), pk=pk)
	if not request.user.is_admin_or_hr:
		if (
			payroll.employee.user_id != request.user.id
			or payroll.status != Payroll.Status.PAID
			or payroll.paid_at is None
		):
			raise PermissionDenied
	payslip, _ = Payslip.objects.get_or_create(payroll=payroll, defaults={'reference': f'PS-{payroll.year}{payroll.month:02d}-{payroll.pk:06d}'})
	response = HttpResponse(content_type='text/csv; charset=utf-8')
	response['Content-Disposition'] = f'attachment; filename="payslip-{payslip.reference}.csv"'
	writer = csv.writer(response)
	write_csv_row(writer, ['Payslip', payslip.reference])
	write_csv_row(writer, ['Employee', payroll.employee.user.get_full_name()])
	write_csv_row(writer, ['Employee ID', payroll.employee.employee_id])
	write_csv_row(writer, ['Period', payroll.period_date.strftime('%A, %d %B %Y') if payroll.period_date else f'{payroll.year}-{payroll.month:02d}'])
	write_csv_row(writer, ['Basic Salary', payroll.basic])
	write_csv_row(writer, ['Gross', payroll.gross])
	write_csv_row(writer, ['CL + SL Used', payroll.cl_sl_days])
	write_csv_row(writer, ['LOP Days', payroll.lop_days])
	write_csv_row(writer, ['LOP Deduction', payroll.lop_deduction])
	write_csv_row(writer, ['Other Deductions', payroll.other_deductions])
	write_csv_row(writer, ['Final Net Salary', payroll.net])
	write_csv_row(writer, ['Status', payroll.get_status_display()])
	return response
