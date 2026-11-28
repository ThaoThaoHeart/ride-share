from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import AvailabilitySerializer, LocationUpdateSerializer
from .services import update_driver_location, set_driver_availability, update_driver_location
from trips.services import broadcast_driver_location
from trips.selectors import has_active_trip


class DriverLocationView(APIView):
    def post(self, request):
        if request.user.role != request.user.Role.DRIVER:
            return Response(
                {"detail": "Only drivers can update location."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = LocationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        driver = update_driver_location(
            user=request.user,
            latitude=serializer.validated_data["latitude"],
            longitude=serializer.validated_data["longitude"],
        )
        broadcast_driver_location(driver)
        return Response({"status": "ok"})
        
class DriverAvailabilityView(APIView):
    def post(self, request):
        if request.user.role != request.user.Role.DRIVER:
            return Response(
                {"detail": "Only drivers can change availability."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = AvailabilitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        is_available = serializer.validated_data["is_available"]
        if is_available and has_active_trip(request.user):
            return Response(
                {"detail": "Finish your current trip before going online."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        driver = set_driver_availability(request.user, is_available)
        return Response({"is_available": driver.is_available})
        