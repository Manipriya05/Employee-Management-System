from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Exists, OuterRef, Sum
from django.shortcuts import render
from django.utils import timezone

from assets.models import Asset, AssetAssignment
from employees.models import Employee
from leaves.models import LeaveRequest
from payroll.models import Payroll
from .models import ActivityLog


@login_required
def dashboard(request):
	employee = getattr(request.user, 'employee_profile', None)
	if not request.user.is_admin_or_hr:
		if employee is None:
			raise PermissionDenied
		context = {
			'employee': employee,
			'leave_requests': LeaveRequest.objects.filter(employee=employee)[:5],
			'payrolls': Payroll.objects.filter(employee=employee)[:6],
			'assignments': employee.asset_assignments.filter(returned_at__isnull=True).select_related('asset'),
		}
		return render(request, 'dashboard/employee.html', context)

	now = timezone.localdate()
	payroll_total = Payroll.objects.filter(year=now.year, month=now.month).aggregate(total=Sum('net'))['total'] or 0
	active_assignments = AssetAssignment.objects.filter(asset_id=OuterRef('pk'), returned_at__isnull=True)
	assigned = Asset.objects.filter(Exists(active_assignments)).count()
	available = Asset.objects.filter(
		condition__in=[Asset.Condition.NEW, Asset.Condition.GOOD, Asset.Condition.FAIR],
	).filter(~Exists(active_assignments)).count()
	pending_requests = LeaveRequest.objects.filter(
		status=LeaveRequest.Status.PENDING,
	).select_related('employee__user', 'leave_type')
	pending_count = pending_requests.count()
	context = {
		'now': now,
		'today': now,
		'employee_count': Employee.objects.count(),
		'active_count': Employee.objects.filter(status=Employee.Status.ACTIVE).count(),
		'pending_leaves': pending_count,
		'pending_count': pending_count,
		'pending_requests': pending_requests,
		'pending_leave_requests': pending_requests,
		'approved_leaves': LeaveRequest.objects.filter(status=LeaveRequest.Status.APPROVED).count(),
		'rejected_leaves': LeaveRequest.objects.filter(status=LeaveRequest.Status.REJECTED).count(),
		'payroll_total': payroll_total,
		'asset_count': Asset.objects.count(),
		'assigned_assets': assigned,
		'available_assets': available,
		'recent_leaves': LeaveRequest.objects.select_related('employee__user', 'leave_type')[:6],
		'activities': ActivityLog.objects.select_related('actor')[:8],
	}
	return render(request, 'dashboard/index.html', context)
