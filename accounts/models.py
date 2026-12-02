from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
	class Role(models.TextChoices):
		ADMIN = 'ADMIN', 'Admin'
		HR = 'HR', 'HR Manager'
		EMPLOYEE = 'EMPLOYEE', 'Employee'

	role = models.CharField(max_length=12, choices=Role.choices, default=Role.EMPLOYEE)

	@property
	def is_admin_or_hr(self):
		return self.is_superuser or self.role in {self.Role.ADMIN, self.Role.HR}

	def save(self, *args, **kwargs):
		if self.is_superuser and self.role == self.Role.EMPLOYEE:
			self.role = self.Role.ADMIN
		self.is_staff = self.is_superuser or self.role == self.Role.ADMIN
		super().save(*args, **kwargs)

	def has_perm(self, perm, obj=None):
		return self.is_superuser or self.role == self.Role.ADMIN or super().has_perm(perm, obj)

	def has_module_perms(self, app_label):
		return self.is_superuser or self.role == self.Role.ADMIN or super().has_module_perms(app_label)
from django.db import models

# Create your models here.
