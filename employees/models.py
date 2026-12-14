from django.conf import settings
from django.db import models


class Employee(models.Model):
	class Status(models.TextChoices):
		ACTIVE = 'ACTIVE', 'Active'
		INACTIVE = 'INACTIVE', 'Inactive'

	user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='employee_profile')
	employee_id = models.CharField(max_length=16, unique=True, blank=True)
	department = models.ForeignKey('departments.Department', on_delete=models.PROTECT, related_name='employees')
	designation = models.ForeignKey('departments.Designation', on_delete=models.PROTECT, related_name='employees')
	joined_on = models.DateField(blank=True, null=True)
	status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
	phone = models.CharField(max_length=30, blank=True)
	address = models.TextField(blank=True)
	emergency_contact = models.CharField(max_length=100, blank=True)

	class Meta:
		ordering = ['employee_id']

	def save(self, *args, **kwargs):
		if not self.employee_id:
			latest = Employee.objects.order_by('-id').first()
			self.employee_id = f'EMP{(latest.id if latest else 0) + 1:05d}'
		super().save(*args, **kwargs)

	def __str__(self):
		return f'{self.employee_id} - {self.user.get_full_name() or self.user.username}'


class PerformanceNote(models.Model):
	employee = models.ForeignKey(
		Employee,
		on_delete=models.CASCADE,
		related_name='performance_notes',
	)
	note = models.TextField()
	created_by = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		on_delete=models.SET_NULL,
		null=True,
		blank=True,
		related_name='created_performance_notes',
	)
	created_at = models.DateTimeField(auto_now_add=True)
	updated_at = models.DateTimeField(auto_now=True)

	class Meta:
		ordering = ['-created_at', '-pk']

	def __str__(self):
		return f'Performance note for {self.employee}'
from django.db import models

# Create your models here.
