from rest_framework import serializers


class LocationUpdateSerializer(serializers.Serializer):
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)

class AvailabilitySerializer(serializers.Serializer):
    is_available = serializers.BooleanField()
    