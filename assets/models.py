from django.conf import settings
from django.db import models


class AssetCategory(models.Model):
	name = models.CharField(max_length=80, unique=True)
	description = models.TextField(blank=True)

	class Meta:
		ordering = ['name']

	def __str__(self):
		return self.name


class Asset(models.Model):
	class Condition(models.TextChoices):
		NEW = 'NEW', 'New'
		GOOD = 'GOOD', 'Good'
		FAIR = 'FAIR', 'Fair'
		NEEDS_REPAIR = 'NEEDS_REPAIR', 'Needs repair'

	asset_id = models.CharField(max_length=16, unique=True, blank=True)
	name = models.CharField(max_length=120)
	category = models.ForeignKey(AssetCategory, on_delete=models.PROTECT, related_name='assets')
	description = models.TextField(blank=True)
	purchase_date = models.DateField(null=True, blank=True)
	purchase_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	condition = models.CharField(max_length=20, choices=Condition.choices, default=Condition.GOOD)

	class Meta:
		ordering = ['asset_id']

	@property
	def is_assigned(self):
		return self.assignments.filter(returned_at__isnull=True).exists()

	@property
	def is_available(self):
		return not self.is_assigned and self.condition != self.Condition.NEEDS_REPAIR

	def save(self, *args, **kwargs):
		if not self.asset_id:
			latest = Asset.objects.order_by('-id').first()
			self.asset_id = f'AST{(latest.id if latest else 0) + 1:05d}'
		super().save(*args, **kwargs)

	def __str__(self):
		return f'{self.asset_id} - {self.name}'


class AssetAssignment(models.Model):
	asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name='assignments')
	employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='asset_assignments')
	assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='asset_assignments_made')
	handover_date = models.DateField(null=True, blank=True)
	assigned_at = models.DateTimeField(auto_now_add=True)
	returned_at = models.DateTimeField(null=True, blank=True)
	notes = models.TextField(blank=True)

	class Meta:
		ordering = ['-assigned_at']

	def __str__(self):
		return f'{self.asset} -> {self.employee}'


class AssetMaintenance(models.Model):
	asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name='maintenance_records')
	reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='maintenance_reports')
	description = models.TextField()
	cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
	reported_at = models.DateTimeField(auto_now_add=True)
	completed_at = models.DateTimeField(null=True, blank=True)

	class Meta:
		ordering = ['-reported_at']

	def __str__(self):
		return f'Maintenance: {self.asset}'
from django.db import models

# Create your models here.
