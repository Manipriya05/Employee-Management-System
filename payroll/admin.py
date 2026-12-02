from django.contrib import admin
from .models import Payroll, Payslip, SalaryStructure

admin.site.register(SalaryStructure)
admin.site.register(Payslip)


@admin.register(Payroll)
class PayrollAdmin(admin.ModelAdmin):
	list_display = ['employee', 'year', 'month', 'gross', 'net', 'status']
	list_filter = ['year', 'month', 'status']
