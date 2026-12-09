from django.db import models


class Department(models.Model):
	name = models.CharField(max_length=100, unique=True)
	code = models.CharField(max_length=12, unique=True)
	description = models.TextField(blank=True)
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ['name']

	def __str__(self):
		return self.name


class Designation(models.Model):
	department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name='designations')
	name = models.CharField(max_length=100)
	description = models.TextField(blank=True)

	class Meta:
		ordering = ['name']
		constraints = [
			models.UniqueConstraint(
				fields=['department', 'name'],
				name='unique_department_designation',
			),
		]

	def __str__(self):
		return self.name
from django.db import models

# Create your models here.
