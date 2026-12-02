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
	ALLOWED_NAMES = (
		'Web Developer',
		'Software Developer',
		'Software Engineer',
		'Business Analyst',
		'Software Testing',
	)

	department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name='designations')
	name = models.CharField(max_length=100, choices=[(name, name) for name in ALLOWED_NAMES])
	description = models.TextField(blank=True)

	class Meta:
		ordering = ['name']
		constraints = [models.UniqueConstraint(fields=['name'], name='unique_designation_name')]

	def __str__(self):
		return self.name
from django.db import models

# Create your models here.
