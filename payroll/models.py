from decimal import Decimal, ROUND_HALF_UP

from django.db import models

from leaves.utils import MONTHLY_CL_SL_ALLOWANCE, approved_monthly_leave_totals


class SalaryStructure(models.Model):
	employee = models.OneToOneField('employees.Employee', on_delete=models.CASCADE, related_name='salary_structure')
	basic = models.DecimalField(max_digits=12, decimal_places=2)
	other_deductions = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	updated_at = models.DateTimeField(auto_now=True)

	@property
	def gross(self):
		return self.basic

	@property
	def deductions(self):
		return self.other_deductions

	@property
	def net(self):
		return self.gross - self.deductions

	def __str__(self):
		return f'Salary structure: {self.employee}'


class Payroll(models.Model):
	class Status(models.TextChoices):
		DRAFT = 'DRAFT', 'Draft'
		PAID = 'PAID', 'Paid'

	employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='payroll_records')
	year = models.PositiveSmallIntegerField()
	month = models.PositiveSmallIntegerField()
	period_date = models.DateField(null=True, blank=True)
	basic = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	deductions = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	cl_sl_days = models.DecimalField(max_digits=5, decimal_places=1, default=0)
	lop_days = models.DecimalField(max_digits=5, decimal_places=1, default=0)
	lop_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	gross = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	net = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	status = models.CharField(max_length=8, choices=Status.choices, default=Status.DRAFT)
	paid_at = models.DateTimeField(null=True, blank=True)
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ['-year', '-month', 'employee__employee_id']
		constraints = [models.UniqueConstraint(fields=['employee', 'year', 'month'], name='unique_employee_payroll_period')]

	def calculate(self):
		structure = self.employee.salary_structure
		self.basic = structure.basic
		leave_totals = approved_monthly_leave_totals(
			[self.employee_id],
			self.year,
			self.month,
		)[self.employee_id]
		self.cl_sl_days = leave_totals['CL'] + leave_totals['SL']
		self.lop_days = max(
			Decimal('0'),
			self.cl_sl_days - MONTHLY_CL_SL_ALLOWANCE,
		)
		self.lop_deduction = (
			self.basic / Decimal('30') * self.lop_days
		).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
		self.deductions = structure.deductions + self.lop_deduction
		self.gross = self.basic
		self.net = self.gross - self.deductions

	@property
	def other_deductions(self):
		return self.deductions - self.lop_deduction

	@property
	def day(self):
		if self.period_date:
			return self.period_date.day
		return None

	@property
	def weekday(self):
		if self.period_date:
			return self.period_date.strftime('%A')
		return None

	def save(self, *args, **kwargs):
		if self._state.adding:
			try:
				self.calculate()
			except SalaryStructure.DoesNotExist:
				pass
		super().save(*args, **kwargs)

	def __str__(self):
		return f'{self.employee} · {self.year}-{self.month:02d}'


class Payslip(models.Model):
	payroll = models.OneToOneField(Payroll, on_delete=models.CASCADE, related_name='payslip')
	reference = models.CharField(max_length=32, unique=True)
	generated_at = models.DateTimeField(auto_now_add=True)

	def __str__(self):
		return self.reference
from django.db import models

# Create your models here.
