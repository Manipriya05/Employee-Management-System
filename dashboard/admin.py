from django.contrib import admin
from .models import ActivityLog

@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
	list_display = ['action', 'actor', 'object_type', 'object_id', 'created_at']
	list_filter = ['created_at', 'action']
	readonly_fields = ['actor', 'action', 'object_type', 'object_id', 'created_at']
