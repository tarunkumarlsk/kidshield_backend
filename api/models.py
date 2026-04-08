from django.db import models
from django.contrib.auth.models import AbstractUser

class User(AbstractUser):
    ROLE_CHOICES = (
        ('parent', 'Parent'),
        ('child', 'Child'),
    )
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='parent')
    email = models.EmailField(unique=True)
    phone_number = models.CharField(max_length=20, blank=True, null=True)
    home_address = models.CharField(max_length=255, blank=True, null=True)
    home_latitude = models.FloatField(blank=True, null=True)
    home_longitude = models.FloatField(blank=True, null=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username', 'role']
    
    def __str__(self):
        return self.email

class Child(models.Model):
    parent = models.ForeignKey(User, on_delete=models.CASCADE, related_name='children')
    name = models.CharField(max_length=100)
    device_id = models.CharField(max_length=255, blank=True, null=True)
    device_name = models.CharField(max_length=255, blank=True, null=True,
                                   help_text="Human-readable device name (e.g. Pixel 7)")
    dob = models.DateField(blank=True, null=True)
    blood_group = models.CharField(max_length=10, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class PairingCode(models.Model):
    code = models.CharField(max_length=4)
    parent = models.ForeignKey(User, on_delete=models.CASCADE)
    # Optional: bound to a specific child for re-linking (None = new device pairing)
    child = models.ForeignKey('Child', on_delete=models.SET_NULL, null=True, blank=True, related_name='pairing_codes')
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)
    
    def __str__(self):
        return f"{self.code} - {self.parent.email}"

class Location(models.Model):
    child = models.ForeignKey(Child, on_delete=models.CASCADE)
    latitude = models.FloatField()
    longitude = models.FloatField()
    timestamp = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.child.name} - {self.latitude},{self.longitude}"

class Alert(models.Model):
    ALERT_TYPES = (
        ('geofence', 'Geofence'),
        ('sos', 'SOS'),
        ('screen_time', 'Screen Time'),
        ('app_misuse', 'App Misuse'),
        ('time_request', 'Time Request'),
    )
    child = models.ForeignKey(Child, on_delete=models.CASCADE)
    alert_type = models.CharField(max_length=20, choices=ALERT_TYPES)
    message = models.TextField()
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.alert_type} - {self.child.name}"

class ScreenUsage(models.Model):
    child = models.ForeignKey(Child, on_delete=models.CASCADE)
    app_name = models.CharField(max_length=255)
    usage_time = models.IntegerField(help_text="Time in minutes")
    date = models.DateField()
    
    class Meta:
        unique_together = ('child', 'app_name', 'date')

    def __str__(self):
        return f"{self.child.name} - {self.app_name}"

class SafeZone(models.Model):
    parent = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    child = models.ForeignKey(Child, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    latitude = models.FloatField()
    longitude = models.FloatField()
    radius = models.FloatField(help_text="Radius in meters")
    is_home = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.name} - {self.child.name}"

class TimelineEvent(models.Model):
    child = models.ForeignKey(Child, on_delete=models.CASCADE, related_name='timeline_events')
    event_name = models.CharField(max_length=255) # e.g. "Arrived at School"
    location_name = models.CharField(max_length=255) # e.g. "Lincoln Elementary"
    event_type = models.CharField(max_length=20, default="ENTER") # ENTER/EXIT
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.child.name} - {self.event_name}"

class ScreenTimeLimit(models.Model):
    """Stores screen time limits set by parents."""
    child = models.ForeignKey(Child, on_delete=models.CASCADE, related_name='screen_time_limits')
    app_name = models.CharField(max_length=255, blank=True, null=True,
                                help_text="Leave blank for overall daily limit")
    limit_minutes = models.IntegerField(help_text="Limit in minutes")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('child', 'app_name')

    def __str__(self):
        app = self.app_name or 'Overall'
        return f"{self.child.name} - {app}: {self.limit_minutes}min"


class BlockedApp(models.Model):
    """Stores apps blocked by a parent for a specific child."""
    child = models.ForeignKey(Child, on_delete=models.CASCADE, related_name='blocked_apps')
    app_name = models.CharField(max_length=255, help_text="App display name or package name")
    blocked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('child', 'app_name')


class PasswordResetOTP(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    otp = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)

    def is_expired(self):
        return timezone.now() > self.expires_at

    def __str__(self):
        return f"OTP for {self.user.email} - {self.otp}"

