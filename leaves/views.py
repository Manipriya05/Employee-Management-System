import calendar
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import User
from accounts.permissions import role_required
from dashboard.utils import log_activity
from employees.models import Employee
from .forms import LeaveRequestForm, LeaveSummaryFilterForm
from .models import LeaveBalance, LeaveRequest
from .services import balances_for_year, monthly_leave_summaries
from .utils import MONTHLY_ACCRUAL_CODES


@login_required
def leave_list(request):
	return render(request, 'leaves/list.html', build_leave_list_context(request))


def build_leave_list_context(request):
	requests = LeaveRequest.objects.select_related('employee__user', 'leave_type', 'reviewer')
	requests = requests.filter(leave_type__code__in=MONTHLY_ACCRUAL_CODES)
	balances = []
	leave_summary_form = None
	leave_summaries = []
	if not request.user.is_admin_or_hr:
		employee = request.user.employee_profile
		requests = requests.filter(employee=employee)
		today = timezone.localdate()
		balances = balances_for_year(employee, today.year, today=today)
	else:
		today = timezone.localdate()
		leave_summary_form = LeaveSummaryFilterForm(request.GET)
		selected_month = date(today.year, today.month, 1)
		if leave_summary_form.is_valid():
			selected_month = leave_summary_form.cleaned_data.get('month') or selected_month
		leave_summaries = monthly_leave_summaries(
			selected_month.year,
			selected_month.month,
		)
	return {
		'leave_requests': requests,
		'balances': balances,
		'leave_summary_form': leave_summary_form,
		'leave_summary_month': selected_month if request.user.is_admin_or_hr else None,
		'leave_summaries': leave_summaries,
	}


@login_required
def leave_calendar(request):
	today = timezone.localdate()
	try:
		year = int(request.GET.get('year', today.year))
		month = int(request.GET.get('month', today.month))
		if not 1 <= month <= 12 or not 2000 <= year <= 2100:
			raise ValueError
	except ValueError:
		year, month = today.year, today.month
	first_day = date(year, month, 1)
	last_day = date(year, month, calendar.monthrange(year, month)[1])
	events = LeaveRequest.objects.filter(
		status__in=[LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED],
		leave_type__code__in=MONTHLY_ACCRUAL_CODES,
		start_date__lte=last_day,
		end_date__gte=first_day,
	).select_related('employee__user', 'leave_type')
	if not request.user.is_admin_or_hr:
		events = events.filter(employee__user=request.user)
	by_day = {}
	for event in events:
		current = max(event.start_date, first_day)
		end = min(event.end_date, last_day)
		while current <= end:
			by_day.setdefault(current, []).append(event)
			current += timedelta(days=1)
	weeks = [
		[{'day': day, 'in_month': day.month == month, 'events': by_day.get(day, [])} for day in week]
		for week in calendar.Calendar().monthdatescalendar(year, month)
	]
	previous = first_day - timedelta(days=1)
	next_month = last_day + timedelta(days=1)
	return render(request, 'leaves/calendar.html', {
		'weeks': weeks,
		'month_name': calendar.month_name[month],
		'year': year,
		'previous': previous,
		'next_month': next_month,
	})


@login_required
def leave_apply(request):
	if request.user.is_admin_or_hr:
		raise PermissionDenied
	employee = request.user.employee_profile
	if request.method == 'POST':
		with transaction.atomic():
			employee = Employee.objects.select_for_update().get(pk=employee.pk)
			form = LeaveRequestForm(request.POST, employee=employee)
			if form.is_valid():
				leave = form.save(commit=False)
				leave.employee = employee
				leave.save()
				log_activity(request.user, 'Applied for leave', leave)
				messages.success(request, 'Leave request submitted.')
				return redirect('leave_list')
	else:
		form = LeaveRequestForm(employee=employee)
	return render(request, 'shared/form.html', {'form': form, 'title': 'Apply for leave', 'cancel_url': 'leave_list'})


@role_required(User.Role.ADMIN, User.Role.HR)
def leave_review(request, pk, decision):
	if request.method != 'POST' or decision not in {'approve', 'reject'}:
		raise PermissionDenied
	with transaction.atomic():
		leave = get_object_or_404(LeaveRequest.objects.select_for_update(), pk=pk)
		if leave.status != LeaveRequest.Status.PENDING:
			messages.error(request, 'This request has already been reviewed.')
			return redirect('leave_list')
		if decision == 'approve':
			if leave.leave_type.code not in MONTHLY_ACCRUAL_CODES:
				balance, _ = LeaveBalance.objects.select_for_update().get_or_create(
					employee=leave.employee,
					leave_type=leave.leave_type,
					year=leave.start_date.year,
					defaults={'remaining_days': leave.leave_type.annual_days},
				)
				if balance.remaining_days < leave.days:
					messages.error(request, 'The employee does not have enough leave balance for this request.')
					return redirect('leave_list')
				balance.remaining_days -= leave.days
				balance.save(update_fields=['remaining_days'])
			leave.status = LeaveRequest.Status.APPROVED
		else:
			leave.status = LeaveRequest.Status.REJECTED
		leave.reviewer = request.user
		leave.reviewed_at = timezone.now()
		leave.save(update_fields=['status', 'reviewer', 'reviewed_at'])
	result = 'approved' if decision == 'approve' else 'declined'
	log_activity(request.user, f'{result.title()} leave request', leave)
	messages.success(request, f'Leave request {result}.')
	return redirect('leave_list')


@login_required
def leave_delete(request, pk):
	leave = get_object_or_404(LeaveRequest, pk=pk)
	if request.user.is_admin_or_hr or leave.employee.user_id != request.user.id:
		raise PermissionDenied
	if request.method == 'POST':
		with transaction.atomic():
			leave = get_object_or_404(LeaveRequest.objects.select_for_update(), pk=pk)
			Employee.objects.select_for_update().get(pk=leave.employee_id)
			if leave.status in {LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED}:
				leave.status = LeaveRequest.Status.CANCELLED
				leave.save(update_fields=['status'])
				log_activity(request.user, 'Cancelled leave request', leave)
				messages.success(request, 'Leave request cancelled.')
			else:
				messages.error(request, 'Only pending or approved requests can be cancelled.')
		return redirect('leave_list')
	return render(request, 'shared/confirm_delete.html', {
		'object': leave,
		'cancel_url': 'leave_list',
		'warning': 'Pending or approved requests can be cancelled. Cancelled requests restore the leave balance.',
	})
