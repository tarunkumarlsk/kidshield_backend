from rest_framework import viewsets, status, generics
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.decorators import action
from django.contrib.auth import authenticate
from django.utils import timezone
import random
from datetime import timedelta, date
from django.core.mail import send_mail
from django.conf import settings
from .models import User, Child, PairingCode, Location, Alert, ScreenUsage, SafeZone, ScreenTimeLimit, TimelineEvent, BlockedApp, PasswordResetOTP
from .serializers import (
    UserSerializer, ChildSerializer, PairingCodeSerializer,
    LocationSerializer, AlertSerializer, ScreenUsageSerializer,
    SafeZoneSerializer, ScreenTimeLimitSerializer, ParentProfileSerializer, TimelineEventSerializer,
    BlockedAppSerializer
)


class RegisterParentView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [AllowAny]


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get('email')
        password = request.data.get('password')

        # Django's authenticate method uses username by default.
        # Since USERNAME_FIELD='email', we pass email as username.
        user = authenticate(username=email, password=password)

        if user is not None:
            if user.role == 'parent':
                name = user.first_name if user.first_name else user.email.split('@')[0].capitalize()
                return Response({
                    'user_id': user.id,
                    'role': user.role,
                    'name': name,
                    'email': user.email,
                    'phone_number': user.phone_number or '',
                    'message': 'Login successful'
                })
            else:
                return Response({'error': 'Not a parent account'}, status=status.HTTP_403_FORBIDDEN)
        return Response({'error': 'Invalid credentials'}, status=status.HTTP_401_UNAUTHORIZED)


class ParentProfileView(APIView):
    """GET /api/parent/{id}/ — return parent name/email/phone.
       PATCH /api/parent/{id}/ — update first_name/phone_number.
    """
    permission_classes = [AllowAny]

    def get(self, request, pk):
        try:
            user = User.objects.get(pk=pk, role='parent')
            serializer = ParentProfileSerializer(user)
            return Response(serializer.data)
        except User.DoesNotExist:
            return Response({'error': 'Parent not found'}, status=status.HTTP_404_NOT_FOUND)

    def patch(self, request, pk):
        try:
            user = User.objects.get(pk=pk, role='parent')
            serializer = ParentProfileSerializer(user, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except User.DoesNotExist:
            return Response({'error': 'Parent not found'}, status=status.HTTP_404_NOT_FOUND)


class GeneratePairingCodeView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        parent_id = request.data.get('parent_id')
        child_id = request.data.get('child_id')  # optional – bind code to a specific child
        try:
            parent = User.objects.get(id=parent_id)
            code = f"{random.randint(0, 9999):04d}"
            expires_at = timezone.now() + timedelta(minutes=10)  # 10 min window

            child = None
            if child_id:
                try:
                    child = Child.objects.get(id=child_id, parent=parent)
                except Child.DoesNotExist:
                    pass  # ignore bad child_id, treat as new-device pairing

            PairingCode.objects.create(code=code, parent=parent, child=child, expires_at=expires_at)
            return Response({'code': code, 'expires_at': expires_at})
        except User.DoesNotExist:
            return Response({'error': 'Parent not found'}, status=status.HTTP_404_NOT_FOUND)


class LinkChildDeviceView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        code = request.data.get('code')
        child_name = request.data.get('child_name')
        device_id = request.data.get('device_id')
        device_name = request.data.get('device_name', '')  # human-readable name

        try:
            pairing = PairingCode.objects.get(code=code, used=False, expires_at__gt=timezone.now())
            child = Child.objects.create(
                parent=pairing.parent,
                name=child_name,
                device_id=device_id,
                device_name=device_name
            )
            pairing.used = True
            pairing.save()
            return Response({'child_id': child.id, 'message': 'Device linked successfully', 'device_name': child.device_name})
        except PairingCode.DoesNotExist:
            return Response({'error': 'Invalid or expired code'}, status=status.HTTP_400_BAD_REQUEST)


class CheckChildByCodeView(APIView):
    """
    Check if a pairing code is valid and whether the linked child already has a profile set up.
    Priority:
      1. If code is bound to a specific child (re-link from profile) → return that child directly
      2. Otherwise look for existing child linked to this parent+device_id
      3. Otherwise create a new child record (first time linking)
    """
    permission_classes = [AllowAny]

    def post(self, request):
        code = request.data.get('code')
        device_id = request.data.get('device_id', '')
        device_name = request.data.get('device_name', '')  # human-readable name

        if not code:
            return Response({'error': 'code is required'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            # Use filter().first() to avoid MultipleObjectsReturned if codes collide
            pairing = PairingCode.objects.filter(
                code=code, 
                used=False, 
                expires_at__gt=timezone.now()
            ).order_by('-id').first()
            
            if not pairing:
                return Response({'error': 'Invalid or expired code'}, status=status.HTTP_400_BAD_REQUEST)
                
            parent = pairing.parent

            # ── Priority 1: code is bound to a specific child (re-link from parent profile) ──
            if pairing.child:
                existing = pairing.child
                # Update device_id and device_name in case they changed
                update_fields = []
                if device_id and existing.device_id != device_id:
                    existing.device_id = device_id
                    update_fields.append('device_id')
                if device_name and existing.device_name != device_name:
                    existing.device_name = device_name
                    update_fields.append('device_name')
                if update_fields:
                    existing.save(update_fields=update_fields)

                is_new = (not existing.name or existing.name == 'Child Device')
                pairing.used = True
                pairing.save()
                return Response({
                    'child_id': existing.id,
                    'child_name': existing.name,
                    'device_name': existing.device_name or '',
                    'is_new': is_new,
                    'message': 'Re-linked to existing child'
                })

            # ── Priority 2: look up by device_id and parent ──
            if device_id:
                existing = Child.objects.filter(parent=parent, device_id=device_id).order_by('-id').first()
                if existing:
                    # Update device_name if it changed
                    if device_name and existing.device_name != device_name:
                        existing.device_name = device_name
                        existing.save(update_fields=['device_name'])
                    is_new = (not existing.name or existing.name == 'Child Device')
                    pairing.used = True
                    pairing.save()
                    return Response({
                        'child_id': existing.id,
                        'child_name': existing.name,
                        'device_name': existing.device_name or '',
                        'is_new': is_new,
                        'message': 'Existing child found by device'
                    })

            # ── Priority 3: brand new child device ──
            child = Child.objects.create(
                parent=parent,
                name='Child Device',
                device_id=device_id,
                device_name=device_name
            )
            pairing.used = True
            pairing.save()
            return Response({
                'child_id': child.id,
                'child_name': child.name,
                'device_name': child.device_name or '',
                'is_new': True,
                'message': 'New child device linked'
            })

        except Exception as e:
            return Response({'error': f'Server error: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class CheckChildStatusView(APIView):
    """
    Child device calls GET /api/pairing/status/?child_id=X to verify it's still linked.
    Returns {linked: true, device_name: "..."}  if Child record exists,
            {linked: false} if deleted (parent unlinked it).
    """
    permission_classes = [AllowAny]

    def get(self, request):
        child_id = request.query_params.get('child_id')
        if not child_id:
            return Response({'error': 'child_id required'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            child = Child.objects.get(id=child_id)
            return Response({
                'linked': True,
                'child_id': child_id,
                'device_name': child.device_name or ''
            })
        except Child.DoesNotExist:
            return Response({'linked': False, 'child_id': child_id})


class LocationViewSet(viewsets.ModelViewSet):
    queryset = Location.objects.all().order_by('-timestamp')
    serializer_class = LocationSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = Location.objects.all().order_by('-timestamp')
        child_id = self.request.query_params.get('child_id', None)
        if child_id is not None:
            queryset = queryset.filter(child_id=child_id)
        return queryset

    def create(self, request, *args, **kwargs):
        """
        Override create: save new location AND delete all previous locations for this child.
        This ensures only ONE location record ever exists per child — no stale American data.
        """
        child_id = request.data.get('child')
        if child_id:
            # Delete old records before saving new one
            Location.objects.filter(child_id=child_id).delete()
        return super().create(request, *args, **kwargs)

    @action(detail=False, methods=['get'], url_path='latest')
    def latest(self, request):
        """GET /locations/latest/?child_id=X — returns the single most recent location."""
        child_id = request.query_params.get('child_id')
        if not child_id:
            return Response({'error': 'child_id required'}, status=status.HTTP_400_BAD_REQUEST)
        loc = Location.objects.filter(child_id=child_id).order_by('-timestamp').first()
        if loc:
            return Response(LocationSerializer(loc).data)
        return Response({'error': 'No location found'}, status=status.HTTP_404_NOT_FOUND)


class AlertViewSet(viewsets.ModelViewSet):
    queryset = Alert.objects.all().order_by('-created_at')
    serializer_class = AlertSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = Alert.objects.all().order_by('-created_at')
        child_id = self.request.query_params.get('child_id', None)
        if child_id is not None:
            queryset = queryset.filter(child_id=child_id)
        return queryset

    def create(self, request, *args, **kwargs):
        # Allow passing 'child_id' or 'child' in the request
        child_id = request.data.get('child') or request.data.get('child_id')
        if not child_id:
            return Response({'error': 'child (ID) is required'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Ensure child exists
        try:
            from .models import Child
            child = Child.objects.get(id=child_id)
        except Child.DoesNotExist:
            return Response({'error': f'Child with ID {child_id} not found'}, status=status.HTTP_404_NOT_FOUND)
            
        return super().create(request, *args, **kwargs)

    @action(detail=True, methods=['patch'], url_path='mark-read')
    def mark_read(self, request, pk=None):
        """Mark a specific alert as read."""
        try:
            alert = Alert.objects.get(pk=pk)
            alert.read = True
            alert.save()
            return Response({'status': 'alert marked as read'})
        except Alert.DoesNotExist:
            return Response({'error': 'Alert not found'}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=True, methods=['post'], url_path='grant-time')
    def grant_time(self, request, pk=None):
        """Grants time from a time_request alert."""
        try:
            alert = Alert.objects.get(pk=pk)
            if alert.alert_type != 'time_request':
                return Response({'error': 'Alert is not a time request'}, status=status.HTTP_400_BAD_REQUEST)
                
            amount = int(request.data.get('minutes', 30))
            
            # Find overall limit
            overall, created = ScreenTimeLimit.objects.get_or_create(
                child=alert.child, 
                app_name__isnull=True,
                defaults={'app_name': None, 'limit_minutes': 120}
            )
            
            overall.limit_minutes += amount
            overall.save()
            
            alert.read = True
            alert.save()
            
            return Response({'status': 'time granted', 'new_limit': overall.limit_minutes})
        except Alert.DoesNotExist:
            return Response({'error': 'Alert not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['patch'], url_path='mark-all-read')
    def mark_all_read(self, request):
        """Mark all alerts for a child as read."""
        child_id = request.data.get('child_id')
        if not child_id:
            return Response({'error': 'child_id required'}, status=status.HTTP_400_BAD_REQUEST)
        Alert.objects.filter(child_id=child_id, read=False).update(read=True)
        return Response({'status': 'all alerts marked as read'})


class ScreenUsageViewSet(viewsets.ModelViewSet):
    queryset = ScreenUsage.objects.all()
    serializer_class = ScreenUsageSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = ScreenUsage.objects.all()
        child_id = self.request.query_params.get('child_id', None)
        date_str = self.request.query_params.get('date', None)
        if child_id is not None:
            queryset = queryset.filter(child_id=child_id)
        if date_str is not None:
            queryset = queryset.filter(date=date_str)
        return queryset

    def create(self, request, *args, **kwargs):
        """Upsert – update existing usage for child+app+date or create new one."""
        child_id = request.data.get('child')
        app_name = request.data.get('app_name')
        usage_time = request.data.get('usage_time')
        date_str = request.data.get('date')

        if not all([child_id, app_name, usage_time, date_str]):
            return Response({'error': 'Missing required fields'}, status=status.HTTP_400_BAD_REQUEST)

        obj, created = ScreenUsage.objects.update_or_create(
            child_id=child_id,
            app_name=app_name,
            date=date_str,
            defaults={'usage_time': int(usage_time)}
        )
        return Response(self.get_serializer(obj).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=False, methods=['post'], url_path='update-all')
    def update_all(self, request):
        """
        Expects: { "child_id": X, "date": "YYYY-MM-DD", "usages": [{"app_name": "A", "usage_time": 10}, ...] }
        Updates or creates all in a single transaction.
        """
        from django.db import transaction
        child_id = request.data.get('child_id')
        date_str = request.data.get('date')
        usages = request.data.get('usages', [])

        if not child_id or not date_str:
            return Response({'error': 'child_id and date are required'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            with transaction.atomic():
                objs = []
                for u in usages:
                    app_name = u.get('app_name')
                    usage_time = u.get('usage_time', 0)
                    if app_name:
                        objs.append(ScreenUsage(
                            child_id=child_id,
                            app_name=app_name,
                            date=date_str,
                            usage_time=int(usage_time)
                        ))
                
                if objs:
                    # Django 4.1+ feature: bulk_create with update_conflicts
                    ScreenUsage.objects.bulk_create(
                        objs,
                        update_conflicts=True,
                        update_fields=['usage_time'],
                        unique_fields=['child_id', 'app_name', 'date']
                    )
            
            return Response({'message': f'Synced {len(objs)} app usages'})
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=False, methods=['post'], url_path='refresh-inventory')
    def refresh_inventory(self, request):
        child_id = request.data.get('child_id')
        apps = request.data.get('apps', [])
        date_today = date.today().isoformat()

        if not child_id:
            return Response({'error': 'child_id is required'}, status=status.HTTP_400_BAD_REQUEST)

        # Clear ALL and replace with new inventory
        ScreenUsage.objects.filter(child_id=child_id).delete()

        objs = [
            ScreenUsage(child_id=child_id, app_name=app_name, usage_time=0, date=date_today)
            for app_name in apps if app_name
        ]
        ScreenUsage.objects.bulk_create(objs, ignore_conflicts=True)

        return Response({'message': f'Device app list refreshed: {len(objs)} apps registered'})


class ChildViewSet(viewsets.ModelViewSet):
    queryset = Child.objects.all()
    serializer_class = ChildSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = Child.objects.all()
        parent_id = self.request.query_params.get('parent_id', None)
        if parent_id is not None:
            queryset = queryset.filter(parent_id=parent_id)
        return queryset

    def destroy(self, request, *args, **kwargs):
        """Explicitly delete child and return 204."""
        try:
            child = self.get_object()
            child_name = child.name
            child.delete()
            return Response(
                {'message': f'Child "{child_name}" unlinked and deleted'},
                status=status.HTTP_204_NO_CONTENT
            )
        except Child.DoesNotExist:
            return Response({'error': 'Child not found'}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=True, methods=['delete'], url_path='unlink')
    def unlink(self, request, pk=None):
        """Alternative unlink endpoint: DELETE /children/{id}/unlink/"""
        try:
            child = Child.objects.get(pk=pk)
            name = child.name
            child.delete()
            return Response({'message': f'{name} unlinked'}, status=status.HTTP_200_OK)
        except Child.DoesNotExist:
            return Response({'error': 'Child not found'}, status=status.HTTP_404_NOT_FOUND)


class SafeZoneViewSet(viewsets.ModelViewSet):
    queryset = SafeZone.objects.all()
    serializer_class = SafeZoneSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = SafeZone.objects.all()
        child_id = self.request.query_params.get('child_id', None)
        if child_id is not None:
            queryset = queryset.filter(child_id=child_id)
        return queryset

        serializer.save(parent=parent)


class TimelineEventViewSet(viewsets.ModelViewSet):
    queryset = TimelineEvent.objects.all().order_by('-timestamp')
    serializer_class = TimelineEventSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = TimelineEvent.objects.all().order_by('-timestamp')
        child_id = self.request.query_params.get('child_id', None)
        if child_id is not None:
            queryset = queryset.filter(child_id=child_id)
        return queryset


class ScreenTimeLimitViewSet(viewsets.ModelViewSet):
    """CRUD for screen time limits (overall and per-app)."""
    queryset = ScreenTimeLimit.objects.all()
    serializer_class = ScreenTimeLimitSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = ScreenTimeLimit.objects.all()
        child_id = self.request.query_params.get('child_id', None)
        if child_id is not None:
            queryset = queryset.filter(child_id=child_id)
        return queryset

    def create(self, request, *args, **kwargs):
        """Upsert – create or update limit for child+app_name combination."""
        child_id = request.data.get('child')
        app_name = request.data.get('app_name', None)  # None = overall limit
        limit_minutes = request.data.get('limit_minutes')

        if not child_id or limit_minutes is None:
            return Response({'error': 'child and limit_minutes are required'},
                            status=status.HTTP_400_BAD_REQUEST)

        obj, created = ScreenTimeLimit.objects.update_or_create(
            child_id=child_id,
            app_name=app_name,
            defaults={'limit_minutes': limit_minutes}
        )
        serializer = self.get_serializer(obj)
        return Response(serializer.data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class AISafetyScoreView(APIView):
    """
    Computes an AI safety score (0-100) for a child based on:
    - Location (in safe zone or not)
    - SOS alerts
    - Screen usage vs limits
    - App misuse alerts
    Returns: score, status (Safe / Warning / Danger), breakdown
    """
    permission_classes = [AllowAny]

    def get(self, request):
        child_id = request.query_params.get('child_id')
        if not child_id:
            return Response({'error': 'child_id is required'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            child = Child.objects.get(id=child_id)
        except Child.DoesNotExist:
            return Response({'error': 'Child not found'}, status=status.HTTP_404_NOT_FOUND)

        score = 100
        breakdown = {}

        # --- SOS alerts in last 24h ---
        sos_cutoff = timezone.now() - timedelta(hours=24)
        sos_count = Alert.objects.filter(child=child, alert_type='sos',
                                         created_at__gte=sos_cutoff).count()
        sos_deduction = min(sos_count * 30, 40)
        score -= sos_deduction
        breakdown['sos_alerts'] = {'count': sos_count, 'deduction': sos_deduction}

        # --- Geofence violations in last 24h ---
        geo_count = Alert.objects.filter(child=child, alert_type='geofence',
                                          created_at__gte=sos_cutoff).count()
        geo_deduction = min(geo_count * 15, 30)
        score -= geo_deduction
        breakdown['geofence_violations'] = {'count': geo_count, 'deduction': geo_deduction}

        # --- Screen time vs limit ---
        today = date.today()
        total_usage = sum(
            s.usage_time for s in ScreenUsage.objects.filter(child=child, date=today)
        )
        # Try fetching overall limit
        try:
            overall_limit = ScreenTimeLimit.objects.get(child=child, app_name__isnull=True)
            if overall_limit.limit_minutes > 0 and total_usage > overall_limit.limit_minutes:
                over_pct = (total_usage - overall_limit.limit_minutes) / overall_limit.limit_minutes
                screen_deduction = min(int(over_pct * 20), 20)
                score -= screen_deduction
                breakdown['screen_time'] = {
                    'usage_minutes': total_usage,
                    'limit_minutes': overall_limit.limit_minutes,
                    'deduction': screen_deduction
                }
            else:
                breakdown['screen_time'] = {'usage_minutes': total_usage, 'deduction': 0}
        except ScreenTimeLimit.DoesNotExist:
            breakdown['screen_time'] = {'usage_minutes': total_usage, 'deduction': 0}

        # --- App misuse ---
        app_misuse_count = Alert.objects.filter(child=child, alert_type='app_misuse',
                                                 created_at__gte=sos_cutoff).count()
        app_deduction = min(app_misuse_count * 10, 20)
        score -= app_deduction
        breakdown['app_misuse'] = {'count': app_misuse_count, 'deduction': app_deduction}

        score = max(0, score)

        if score >= 75:
            safety_status = 'Safe'
            color = '#10B981'
        elif score >= 40:
            safety_status = 'Warning'
            color = '#F59E0B'
        else:
            safety_status = 'Danger'
            color = '#EF4444'

        return Response({
            'child_id': child_id,
            'score': score,
            'status': safety_status,
            'color': color,
            'breakdown': breakdown
        })


class BlockedAppViewSet(viewsets.ViewSet):
    """Parent blocks/unblocks apps for a child. Child polls for their blocked list."""
    permission_classes = [AllowAny]

    def list(self, request):
        """GET /api/blocked-apps/?child_id=X — returns list of blocked app names."""
        child_id = request.query_params.get('child_id')
        if not child_id:
            return Response({'error': 'child_id required'}, status=status.HTTP_400_BAD_REQUEST)
        apps = BlockedApp.objects.filter(child_id=child_id).values_list('app_name', flat=True)
        return Response(list(apps))

    def create(self, request):
        """POST /api/blocked-apps/ — block an app."""
        child_id = request.data.get('child_id')
        app_name = request.data.get('app_name')
        if not child_id or not app_name:
            return Response({'error': 'child_id and app_name required'}, status=status.HTTP_400_BAD_REQUEST)
        obj, created = BlockedApp.objects.get_or_create(child_id=child_id, app_name=app_name)
        return Response({'id': obj.id, 'app_name': obj.app_name, 'blocked': True}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    def destroy(self, request, pk=None):
        """DELETE /api/blocked-apps/{id}/ — unblock an app."""
        try:
            obj = BlockedApp.objects.get(pk=pk)
            obj.delete()
            return Response({'blocked': False}, status=status.HTTP_200_OK)
        except BlockedApp.DoesNotExist:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=False, methods=['delete'], url_path='unblock')
    def unblock_by_name(self, request):
        """DELETE /api/blocked-apps/unblock/?child_id=X&app_name=Y — unblock by name."""
        child_id = request.query_params.get('child_id')
        app_name = request.query_params.get('app_name')
        deleted, _ = BlockedApp.objects.filter(child_id=child_id, app_name=app_name).delete()
        return Response({'unblocked': deleted > 0})


class RequestOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get('email')
        if not email:
            return Response({'error': 'Email is required'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.get(email=email)
            # Generate 6-digit OTP
            otp_code = f"{random.randint(100000, 999999)}"
            expiry = timezone.now() + timedelta(minutes=10)
            
            # Deactivate old OTPs for this user
            PasswordResetOTP.objects.filter(user=user, used=False).update(used=True)
            
            PasswordResetOTP.objects.create(user=user, otp=otp_code, expires_at=expiry)
            
            # Send Email
            subject = 'Your KidShield Password Reset OTP'
            message = f'Hi {user.first_name or user.email},\n\nYour OTP for password reset is: {otp_code}\nThis code expires in 10 minutes.\n\nStay Safe,\nKidShield Team'
            
            try:
                send_mail(
                    subject,
                    message,
                    settings.EMAIL_HOST_USER,
                    [email],
                    fail_silently=False,
                )
                return Response({'message': 'OTP sent successfully to your registered email.'})
            except Exception as e:
                # If email fails, in dev we might want to return the code for testing, 
                # but for security we should just log it.
                print(f"Email failed: {e}")
                return Response({'error': 'Failed to send email. Check SMTP settings.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        except User.DoesNotExist:
            # For security, we don't reveal if user exists, but here we'll be helpful for now
            return Response({'error': 'User with this email not found.'}, status=status.HTTP_404_NOT_FOUND)


class VerifyOTPResetPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get('email')
        otp_code = request.data.get('otp')
        new_password = request.data.get('new_password')

        if not all([email, otp_code, new_password]):
            return Response({'error': 'Email, OTP, and New Password are required'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.get(email=email)
            otp_record = PasswordResetOTP.objects.filter(
                user=user, 
                otp=otp_code, 
                used=False, 
                expires_at__gt=timezone.now()
            ).first()

            if not otp_record:
                return Response({'error': 'Invalid or expired OTP.'}, status=status.HTTP_400_BAD_REQUEST)

            # Reset password
            user.set_password(new_password)
            user.save()

            # Mark OTP as used
            otp_record.used = True
            otp_record.save()

            return Response({'message': 'Password reset successful. You can now login with your new password.'})

        except User.DoesNotExist:
            return Response({'error': 'User not found.'}, status=status.HTTP_404_NOT_FOUND)

