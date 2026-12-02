from django.contrib import admin
from .models import Asset, AssetAssignment, AssetCategory, AssetMaintenance

admin.site.register(AssetCategory)
admin.site.register(AssetMaintenance)


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
	list_display = ['asset_id', 'name', 'category', 'condition', 'purchase_cost']
	list_filter = ['category', 'condition']
	search_fields = ['asset_id', 'name']


@admin.register(AssetAssignment)
class AssetAssignmentAdmin(admin.ModelAdmin):
	list_display = ['asset', 'employee', 'assigned_at', 'returned_at']
	list_filter = ['assigned_at', 'returned_at']
