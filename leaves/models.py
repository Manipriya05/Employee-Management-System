from decimal import Decimal

from django.conf import settings
from django.db import models


class LeaveType(models.Model):
	name = models.CharField(max_length=60, unique=True)
	code = models.CharField(max_length=8, unique=True)
	annual_days = models.DecimalField(max_digits=5, decimal_places=1, default=0)
	is_paid = models.BooleanField(default=True)

	class Meta:
		ordering = ['name']

	def __str__(self):
		return self.name


class LeaveBalance(models.Model):
	employee = models.ForeignKey('employees.Employee', on_delete=models.CASCADE, related_name='leave_balances')
	leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name='balances')
	year = models.PositiveSmallIntegerField()
	remaining_days = models.DecimalField(max_digits=5, decimal_places=1)

	class Meta:
		constraints = [models.UniqueConstraint(fields=['employee', 'leave_type', 'year'], name='unique_employee_leave_balance')]

	def __str__(self):
		return f'{self.employee} · {self.leave_type} · {self.year}'


class LeaveRequest(models.Model):
	class Status(models.TextChoices):
		PENDING = 'PENDING', 'Pending'
		APPROVED = 'APPROVED', 'Approved'
		REJECTED = 'REJECTED', 'Rejected'
		CANCELLED = 'CANCELLED', 'Cancelled'

	class Duration(models.TextChoices):
		FULL_DAY = 'FULL', 'Full day'
		HALF_DAY = 'HALF', 'Half day'

	employee = models.ForeignKey('employees.Employee', on_delete=models.CASCADE, related_name='leave_requests')
	leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name='requests')
	start_date = models.DateField()
	end_date = models.DateField()
	duration = models.CharField(max_length=4, choices=Duration.choices, null=True, blank=True)
	reason = models.TextField()
	status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
	reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_leave_requests')
	reviewed_at = models.DateTimeField(null=True, blank=True)
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ['-created_at']

	@property
	def days(self):
		if self.duration == self.Duration.HALF_DAY:
			return Decimal('0.5')
		return Decimal((self.end_date - self.start_date).days + 1)

	def __str__(self):
		return f'{self.employee} · {self.leave_type} · {self.start_date}'
from django.db import models

# Create your models here.
