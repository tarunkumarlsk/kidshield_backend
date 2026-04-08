from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    RegisterParentView, LoginView, GeneratePairingCodeView,
    LinkChildDeviceView, CheckChildByCodeView, CheckChildStatusView,
    LocationViewSet, AlertViewSet, ScreenUsageViewSet,
    ChildViewSet, SafeZoneViewSet, ScreenTimeLimitViewSet, AISafetyScoreView,
    ParentProfileView, TimelineEventViewSet, BlockedAppViewSet,
    RequestOTPView, VerifyOTPResetPasswordView
)

router = DefaultRouter()
router.register(r'locations', LocationViewSet)
router.register(r'alerts', AlertViewSet)
router.register(r'screen-usage', ScreenUsageViewSet)
router.register(r'children', ChildViewSet)
router.register(r'safe-zones', SafeZoneViewSet)
router.register(r'screen-time-limits', ScreenTimeLimitViewSet)
router.register(r'timeline-events', TimelineEventViewSet)
router.register(r'blocked-apps', BlockedAppViewSet, basename='blocked-apps')

urlpatterns = [
    path('auth/register/', RegisterParentView.as_view(), name='register'),
    path('auth/login/', LoginView.as_view(), name='login'),
    path('pairing/generate/', GeneratePairingCodeView.as_view(), name='generate-pairing-code'),
    path('pairing/link/', LinkChildDeviceView.as_view(), name='link-child-device'),
    path('pairing/check/', CheckChildByCodeView.as_view(), name='check-child-by-code'),
    path('pairing/status/', CheckChildStatusView.as_view(), name='check-child-status'),
    path('ai-score/', AISafetyScoreView.as_view(), name='ai-safety-score'),
    path('parent/<int:pk>/', ParentProfileView.as_view(), name='parent-profile'),
    path('auth/forgot-password/request/', RequestOTPView.as_view(), name='forgot-password-request'),
    path('auth/forgot-password/reset/', VerifyOTPResetPasswordView.as_view(), name='forgot-password-reset'),
    path('', include(router.urls)),
]
