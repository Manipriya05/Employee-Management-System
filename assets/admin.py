from django.contrib import admin
from django.db.models import Q

from accounts.models import User
from .models import Asset, AssetAssignment, AssetCategory, AssetMaintenance

admin.site.register(AssetMaintenance)


@admin.register(AssetCategory)
class AssetCategoryAdmin(admin.ModelAdmin):
	list_display = ['name']

	def has_module_permission(self, request):
		return request.user.is_superuser or request.user.role == User.Role.ADMIN

	def has_view_permission(self, request, obj=None):
		return self.has_module_permission(request)

	def has_add_permission(self, request):
		return self.has_module_permission(request)

	def has_change_permission(self, request, obj=None):
		return self.has_module_permission(request)

	def has_delete_permission(self, request, obj=None):
		if not self.has_module_permission(request):
			return False
		if obj and Asset.objects.filter(
			Q(category=obj) | Q(name=obj.name),
		).exists():
			return False
		return True

	def save_model(self, request, obj, form, change):
		previous_name = (
			AssetCategory.objects.get(pk=obj.pk).name
			if change
			else None
		)
		super().save_model(request, obj, form, change)
		if previous_name and previous_name != obj.name:
			Asset.objects.filter(
				category=obj,
				name=previous_name,
			).update(name=obj.name)


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
	list_display = ['asset_id', 'name', 'category', 'condition']
	list_filter = ['category', 'condition']
	search_fields = ['asset_id', 'name']
	exclude = ['purchase_date', 'purchase_cost']


@admin.register(AssetAssignment)
class AssetAssignmentAdmin(admin.ModelAdmin):
	list_display = ['asset', 'employee', 'handover_date', 'assigned_at', 'returned_at']
	list_filter = ['assigned_at', 'returned_at']
