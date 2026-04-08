from rest_framework import serializers
from .models import User, Child, PairingCode, Location, Alert, ScreenUsage, SafeZone, ScreenTimeLimit, TimelineEvent, BlockedApp
from django.contrib.auth.hashers import make_password

class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)
    username = serializers.CharField(required=False)
    name = serializers.CharField(source='first_name', required=False, allow_blank=True)

    class Meta:
        model = User
        fields = ('id', 'email', 'role', 'password', 'date_joined', 'username',
                  'first_name', 'last_name', 'phone_number', 'name')

    def create(self, validated_data):
        validated_data['password'] = make_password(validated_data.get('password'))
        # ensure username is distinct and not null because it's required by AbstractUser
        validated_data['username'] = validated_data['email']
        return super(UserSerializer, self).create(validated_data)


class ParentProfileSerializer(serializers.ModelSerializer):
    """Lightweight read/update serializer for the parent's own profile."""
    name = serializers.CharField(source='first_name', required=False, allow_blank=True)

    class Meta:
        model = User
        fields = ('id', 'email', 'name', 'phone_number', 'date_joined', 'home_address', 'home_latitude', 'home_longitude')
        read_only_fields = ('id', 'email', 'date_joined')

class ChildSerializer(serializers.ModelSerializer):
    device = serializers.CharField(source='device_id', read_only=True)
    online = serializers.SerializerMethodField()

    class Meta:
        model = Child
        fields = ('id', 'name', 'device', 'device_name', 'dob', 'blood_group', 'online', 'created_at', 'parent')
        read_only_fields = ('created_at',)
        extra_kwargs = {
            'parent': {'required': False}
        }

    def get_online(self, obj):
        return True  # Simulate online status

class PairingCodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = PairingCode
        fields = '__all__'

class LocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Location
        fields = '__all__'

class AlertSerializer(serializers.ModelSerializer):
    class Meta:
        model = Alert
        fields = '__all__'

class ScreenUsageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ScreenUsage
        fields = '__all__'

class TimelineEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = TimelineEvent
        fields = '__all__'

class SafeZoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = SafeZone
        fields = ('id', 'parent', 'child', 'name', 'latitude', 'longitude', 'radius', 'is_home', 'created_at')
        extra_kwargs = {
            'parent': {'required': False, 'allow_null': True}
        }

class ScreenTimeLimitSerializer(serializers.ModelSerializer):
    class Meta:
        model = ScreenTimeLimit
        fields = '__all__'


class BlockedAppSerializer(serializers.ModelSerializer):
    class Meta:
        model = BlockedApp
        fields = ('id', 'child', 'app_name', 'blocked_at')
        read_only_fields = ('id', 'blocked_at')
