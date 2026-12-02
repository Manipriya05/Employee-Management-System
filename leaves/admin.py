from django.contrib import admin
from .models import LeaveBalance, LeaveRequest, LeaveType

admin.site.register(LeaveType)
admin.site.register(LeaveBalance)


@admin.register(LeaveRequest)
class LeaveRequestAdmin(admin.ModelAdmin):
	list_display = ['employee', 'leave_type', 'start_date', 'end_date', 'status', 'reviewer']
	list_filter = ['status', 'leave_type']
	search_fields = ['employee__employee_id', 'employee__user__last_name']
