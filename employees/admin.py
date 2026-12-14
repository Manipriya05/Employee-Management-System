from django.contrib import admin
from .models import Employee

@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
	list_display = ['employee_id', 'user', 'department', 'designation', 'joined_on', 'status']
	list_filter = ['status', 'department', 'payroll_records__month', 'salary_structure__basic']
	search_fields = ['employee_id', 'user__first_name', 'user__last_name', 'user__email']
