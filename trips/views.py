from django.contrib.gis.geos import Point
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from trips.models import Trip
from trips.selectors import trips_for_driver, trips_for_participant, trips_for_rider
from trips.serializers import (
    RequestTripSerializer,
    TransitionTripSerializer,
    TripSerializer,
)
from trips.services import InvalidTripTransition, create_trip, transition_trip
from trips.tasks import match_trip_task


def to_point(coordinate):
    return Point(coordinate["longitude"], coordinate["latitude"], srid=4326)


class TripListCreateView(APIView):
    def get(self, request):
        if request.user.role == request.user.Role.DRIVER:
            trips = trips_for_driver(request.user)
        else:
            trips = trips_for_rider(request.user)
        return Response(TripSerializer(trips, many=True).data)

    def post(self, request):
        if request.user.role != request.user.Role.RIDER:
            return Response(
                {"detail": "Only riders can request trips."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = RequestTripSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        trip = create_trip(
            rider=request.user,
            pickup_location=to_point(serializer.validated_data["pickup"]),
            dropoff_location=to_point(serializer.validated_data["dropoff"]),
        )
        match_trip_task.delay(trip.id)
        return Response(TripSerializer(trip).data, status=status.HTTP_201_CREATED)


class TripTransitionView(APIView):
    def post(self, request, trip_id):
        trip = get_object_or_404(trips_for_participant(request.user), pk=trip_id)
        serializer = TransitionTripSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target_status = serializer.validated_data["status"]
        if (
            request.user.role == request.user.Role.RIDER
            and target_status != Trip.Status.CANCELLED
        ):
            return Response(
                {"detail": "Riders can only cancel trips."},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            transition_trip(trip, target_status)
        except InvalidTripTransition as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(TripSerializer(trip).data)
        