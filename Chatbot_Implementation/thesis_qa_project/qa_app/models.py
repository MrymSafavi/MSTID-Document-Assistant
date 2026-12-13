from django.db import models

# Create your models here.


from django.db import models
from django.contrib.auth.models import User

class UserAccessProfile(models.Model):
    ACCESS_CHOICES = (
        ('public', 'سطح عمومی (فقط فراخوان و سوالات متداول)'),
        ('full', 'سطح کامل (شامل پایان‌نامه‌ها و تمام مستندات)'),
    )
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='access_profile')
    access_level = models.CharField(max_length=10, choices=ACCESS_CHOICES, default='full')
    department = models.CharField(max_length=100, blank=True, null=True, verbose_name="دپارتمان / واحد")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.get_access_level_display()}"


def user_has_full_access(user) -> bool:
    """Helper to check if the current request.user is authenticated and authorized for full access."""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser or user.is_staff:
        return True
    profile = getattr(user, 'access_profile', None)
    return profile is not None and profile.access_level == 'full'