from django.contrib import messages
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render

from accounts.models import User
from accounts.permissions import role_required
from dashboard.utils import log_activity
from .forms import DepartmentForm, DesignationForm
from .models import Department, Designation


@role_required(User.Role.ADMIN, User.Role.HR)
def department_list(request):
	return render(request, 'departments/list.html', {
		'departments': Department.objects.prefetch_related('designations'),
		'designations': Designation.objects.select_related('department'),
	})


@role_required(User.Role.ADMIN, User.Role.HR)
def department_create(request):
	form = DepartmentForm(request.POST or None)
	if form.is_valid():
		item = form.save()
		log_activity(request.user, 'Created department', item)
		messages.success(request, 'Department created.')
		return redirect('department_list')
	return render(request, 'shared/form.html', {'form': form, 'title': 'Add department', 'cancel_url': 'department_list'})


@role_required(User.Role.ADMIN, User.Role.HR)
def department_update(request, pk):
	item = get_object_or_404(Department, pk=pk)
	form = DepartmentForm(request.POST or None, instance=item)
	if form.is_valid():
		form.save()
		messages.success(request, 'Department updated.')
		return redirect('department_list')
	return render(request, 'shared/form.html', {'form': form, 'title': 'Edit department', 'cancel_url': 'department_list'})


@role_required(User.Role.ADMIN)
def department_delete(request, pk):
	item = get_object_or_404(Department, pk=pk)
	if request.method == 'POST':
		try:
			item.delete()
			messages.success(request, 'Department deleted.')
		except ProtectedError:
			messages.error(request, 'This department still has employees or designations and cannot be deleted.')
		return redirect('department_list')
	return render(request, 'shared/confirm_delete.html', {'object': item, 'cancel_url': 'department_list'})


@role_required(User.Role.ADMIN, User.Role.HR)
def designation_create(request):
	form = DesignationForm(request.POST or None)
	if form.is_valid():
		form.save()
		messages.success(request, 'Job title added.')
		return redirect('department_list')
	return render(request, 'shared/form.html', {'form': form, 'title': 'Add job title', 'cancel_url': 'department_list'})


@role_required(User.Role.ADMIN, User.Role.HR)
def designation_update(request, pk):
	item = get_object_or_404(Designation, pk=pk)
	form = DesignationForm(request.POST or None, instance=item)
	if form.is_valid():
		form.save()
		messages.success(request, 'Job title updated.')
		return redirect('department_list')
	return render(request, 'shared/form.html', {'form': form, 'title': 'Edit job title', 'cancel_url': 'department_list'})


@role_required(User.Role.ADMIN)
def designation_delete(request, pk):
	item = get_object_or_404(Designation, pk=pk)
	if request.method == 'POST':
		try:
			item.delete()
			messages.success(request, 'Job title deleted.')
		except ProtectedError:
			messages.error(request, 'This job title is used by employees and cannot be deleted.')
		return redirect('department_list')
	return render(request, 'shared/confirm_delete.html', {'object': item, 'cancel_url': 'department_list'})
