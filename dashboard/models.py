from django.conf import settings
from django.db import models


class ActivityLog(models.Model):
	actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='activity_logs')
	action = models.CharField(max_length=120)
	object_type = models.CharField(max_length=80, blank=True)
	object_id = models.CharField(max_length=40, blank=True)
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ['-created_at']

	def __str__(self):
		return f'{self.action} · {self.created_at:%Y-%m-%d %H:%M}'
from django.db import models

# Create your models here.
