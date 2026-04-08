from django.contrib import admin
from .models import (
    User, Child, PairingCode, Location, Alert, ScreenUsage,
    SafeZone, ScreenTimeLimit, BlockedApp, TimelineEvent, PasswordResetOTP
)

admin.site.register(User)
admin.site.register(Child)
admin.site.register(PairingCode)
admin.site.register(Location)
admin.site.register(Alert)
admin.site.register(ScreenUsage)
admin.site.register(SafeZone)
admin.site.register(ScreenTimeLimit)
admin.site.register(BlockedApp)
admin.site.register(TimelineEvent)
admin.site.register(PasswordResetOTP)