from django.contrib import admin

# Register your models here.

from django.contrib import admin
from .models import UserAccessProfile

@admin.register(UserAccessProfile)
class UserAccessProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'access_level', 'department', 'created_at')
    list_filter = ('access_level',)
    search_fields = ('user__username', 'user__email', 'department')