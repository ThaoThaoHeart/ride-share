from rest_framework import serializers

from trips.models import Trip


class CoordinateSerializer(serializers.Serializer):
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)


class RequestTripSerializer(serializers.Serializer):
    pickup = CoordinateSerializer()
    dropoff = CoordinateSerializer()


class TransitionTripSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Trip.Status.choices)


class TripSerializer(serializers.ModelSerializer):
    rider_username = serializers.CharField(source="rider.username", read_only=True)
    driver_username = serializers.CharField(
        source="driver.user.username",
        read_only=True,
        default=None,
    )
    pickup = serializers.SerializerMethodField()
    dropoff = serializers.SerializerMethodField()

    class Meta:
        model = Trip
        fields = [
            "id",
            "status",
            "pickup",
            "dropoff",
            "rider_username",
            "driver_username",
            "requested_at",
        ]

    def get_pickup(self, trip):
        return {"latitude": trip.pickup_location.y, "longitude": trip.pickup_location.x}

    def get_dropoff(self, trip):
        return {"latitude": trip.dropoff_location.y, "longitude": trip.dropoff_location.x}
        