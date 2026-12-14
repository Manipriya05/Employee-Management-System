from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import User
from accounts.permissions import role_required
from dashboard.utils import log_activity
from .forms import AssetAssignmentForm, AssetForm, AssetMaintenanceForm
from .models import Asset, AssetAssignment, AssetMaintenance


@login_required
def asset_list(request):
	assets = Asset.objects.select_related('category').prefetch_related('assignments__employee__user')
	if not request.user.is_admin_or_hr:
		assets = assets.filter(assignments__employee__user=request.user, assignments__returned_at__isnull=True).distinct()
	return render(request, 'assets/list.html', {'assets': assets})


@role_required(User.Role.ADMIN, User.Role.HR)
def asset_create(request):
	form = AssetForm(request.POST or None)
	if form.is_valid():
		with transaction.atomic():
			asset = form.save()
			employee = form.cleaned_data.get('employee')
			if employee:
				AssetAssignment.objects.create(
					asset=asset,
					employee=employee,
					assigned_by=request.user,
					handover_date=form.cleaned_data['handover_date'],
				)
		log_activity(request.user, 'Added asset', asset)
		messages.success(request, 'Asset added to inventory.')
		return redirect('asset_list')
	return render(request, 'shared/form.html', {'form': form, 'title': 'Add asset', 'cancel_url': 'asset_list'})


@role_required(User.Role.ADMIN, User.Role.HR)
def asset_update(request, pk):
	asset = get_object_or_404(Asset, pk=pk)
	form = AssetForm(request.POST or None, instance=asset)
	if form.is_valid():
		with transaction.atomic():
			form.save()
			employee = form.cleaned_data.get('employee')
			handover_date = form.cleaned_data.get('handover_date')
			active_assignment = asset.assignments.filter(
				returned_at__isnull=True,
			).first()
			if active_assignment and active_assignment.employee_id == getattr(employee, 'pk', None):
				if handover_date and active_assignment.handover_date != handover_date:
					active_assignment.handover_date = handover_date
					active_assignment.save(update_fields=['handover_date'])
			else:
				if active_assignment:
					active_assignment.returned_at = timezone.now()
					active_assignment.save(update_fields=['returned_at'])
				if employee:
					AssetAssignment.objects.create(
						asset=asset,
						employee=employee,
						assigned_by=request.user,
						handover_date=handover_date,
					)
		messages.success(request, 'Asset updated.')
		return redirect('asset_list')
	return render(request, 'shared/form.html', {'form': form, 'title': 'Edit asset', 'cancel_url': 'asset_list'})


@role_required(User.Role.ADMIN, User.Role.HR)
def asset_delete(request, pk):
	asset = get_object_or_404(Asset, pk=pk)
	if request.method == 'POST':
		try:
			asset.delete()
			messages.success(request, 'Asset deleted.')
		except ProtectedError:
			messages.error(request, 'This asset has assignment history and cannot be deleted.')
		return redirect('asset_list')
	return render(request, 'shared/confirm_delete.html', {'object': asset, 'cancel_url': 'asset_list'})


@role_required(User.Role.ADMIN, User.Role.HR)
def assignment_list(request):
	assignments = AssetAssignment.objects.select_related(
		'asset',
		'employee__user',
		'assigned_by',
	)
	return render(request, 'assets/assignments.html', {
		'assignments': assignments,
	})


@role_required(User.Role.ADMIN, User.Role.HR)
def maintenance_list(request):
	maintenance_records = AssetMaintenance.objects.select_related(
		'asset',
		'reported_by',
	)
	return render(request, 'assets/maintenance.html', {
		'maintenance_records': maintenance_records,
	})


@role_required(User.Role.ADMIN, User.Role.HR)
def assignment_create(request):
	form = AssetAssignmentForm(request.POST or None)
	if form.is_valid():
		assignment = form.save(commit=False)
		assignment.assigned_by = request.user
		assignment.save()
		log_activity(request.user, 'Assigned asset', assignment)
		messages.success(request, 'Asset assigned.')
		return redirect('assignment_list')
	return render(request, 'shared/form.html', {'form': form, 'title': 'Assign asset', 'cancel_url': 'assignment_list'})


@role_required(User.Role.ADMIN, User.Role.HR)
def assignment_return(request, pk):
	if request.method != 'POST':
		raise PermissionDenied
	assignment = get_object_or_404(AssetAssignment, pk=pk, returned_at__isnull=True)
	assignment.returned_at = timezone.now()
	assignment.save(update_fields=['returned_at'])
	log_activity(request.user, 'Returned asset', assignment)
	messages.success(request, 'Asset returned to inventory.')
	return redirect('assignment_list')


@role_required(User.Role.ADMIN, User.Role.HR)
def maintenance_create(request):
	form = AssetMaintenanceForm(request.POST or None)
	if form.is_valid():
		record = form.save(commit=False)
		record.reported_by = request.user
		record.save()
		messages.success(request, 'Maintenance record added.')
		return redirect('maintenance_list')
	return render(request, 'shared/form.html', {'form': form, 'title': 'Record maintenance', 'cancel_url': 'maintenance_list'})
