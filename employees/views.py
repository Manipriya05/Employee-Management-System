from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from accounts.models import User
from accounts.permissions import role_required
from dashboard.utils import log_activity
from .forms import EmployeeFilterForm, EmployeeForm, EmployeeSelfServiceForm
from .models import Employee


@login_required
def employee_list(request):
	if not request.user.is_admin_or_hr:
		return redirect('employee_detail', pk=request.user.employee_profile.pk)
	return render(request, 'employees/list.html', build_employee_list_context(request))


def build_employee_list_context(request):
	query = request.GET.get('q', '').strip()
	filter_form = EmployeeFilterForm(request.GET)
	employees = Employee.objects.select_related('user', 'department', 'designation')
	if query:
		employees = employees.filter(Q(employee_id__icontains=query) | Q(user__first_name__icontains=query) | Q(user__last_name__icontains=query) | Q(designation__name__icontains=query))
	if filter_form.is_valid():
		role = filter_form.cleaned_data['role']
		status = filter_form.cleaned_data['status']
		joined_month = filter_form.cleaned_data['joined_month']
		if role:
			employees = employees.filter(designation__name=role)
		if status:
			employees = employees.filter(status=status)
		if joined_month:
			employees = employees.filter(
				joined_on__year=joined_month.year,
				joined_on__month=joined_month.month,
			)
	return {
		'employees': employees,
		'query': query,
		'filter_form': filter_form,
		'has_filters': bool(query or filter_form.has_changed()),
	}


@login_required
def employee_detail(request, pk):
	employee = get_object_or_404(Employee.objects.select_related('user', 'department', 'designation'), pk=pk)
	if not request.user.is_admin_or_hr and employee.user_id != request.user.id:
		raise PermissionDenied
	return render(request, 'employees/detail.html', {'employee': employee})


@login_required
def employee_profile_update(request):
	if request.user.is_admin_or_hr:
		raise PermissionDenied
	employee = request.user.employee_profile
	form = EmployeeSelfServiceForm(request.POST or None, instance=employee)
	if form.is_valid():
		form.save()
		messages.success(request, 'Your contact information was updated.')
		return redirect('employee_detail', pk=employee.pk)
	return render(request, 'shared/form.html', {'form': form, 'title': 'Update my profile', 'cancel_url': 'employee_detail', 'cancel_url_args': [employee.pk]})


@role_required(User.Role.ADMIN, User.Role.HR)
def employee_create(request):
	form = EmployeeForm(request.POST or None)
	if form.is_valid():
		employee = form.save()
		log_activity(request.user, 'Created employee', employee)
		messages.success(
			request,
			f"Employee created successfully. Username: {employee.user.username}",
		)
		if form.generated_password:
			response = render(
				request,
				'employees/detail.html',
				{
					'employee': employee,
					'generated_password': form.generated_password,
				},
			)
			response['Cache-Control'] = 'no-store'
			return response
		return redirect('employee_detail', pk=employee.pk)
	response = render(request, 'shared/form.html', {
		'form': form,
		'title': 'Add employee',
		'cancel_url': 'employee_list',
		'show_password_tools': True,
	})
	response['Cache-Control'] = 'no-store'
	return response


@role_required(User.Role.ADMIN, User.Role.HR)
def employee_update(request, pk):
	employee = get_object_or_404(Employee, pk=pk)
	form = EmployeeForm(request.POST or None, instance=employee)
	if form.is_valid():
		employee = form.save()
		log_activity(request.user, 'Updated employee', employee)
		messages.success(request, 'Employee details updated.')
		return redirect('employee_detail', pk=employee.pk)
	return render(request, 'shared/form.html', {'form': form, 'title': 'Edit employee', 'cancel_url': 'employee_list'})


@role_required(User.Role.ADMIN, User.Role.HR)
def employee_delete(request, pk):
	employee = get_object_or_404(Employee, pk=pk)
	if request.method == 'POST':
		try:
			with transaction.atomic():
				user = employee.user
				employee.delete()
				user.delete()
			log_activity(request.user, 'Deleted employee', employee)
			messages.success(request, 'Employee and linked login were deleted.')
		except ProtectedError:
			messages.error(request, 'This employee has payroll or asset history and cannot be deleted. Mark the employee inactive instead.')
		return redirect('employee_list')
	return render(request, 'shared/confirm_delete.html', {'object': employee, 'cancel_url': 'employee_list'})
