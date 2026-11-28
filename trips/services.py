from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

from drivers.services import nearby_drivers
from trips.models import Trip

MATCH_RADIUS_KM = 3

ALLOWED_TRANSITIONS = {
    Trip.Status.REQUESTED: {Trip.Status.MATCHED, Trip.Status.CANCELLED},
    Trip.Status.MATCHED: {Trip.Status.DRIVER_ARRIVING, Trip.Status.CANCELLED},
    Trip.Status.DRIVER_ARRIVING: {Trip.Status.IN_PROGRESS, Trip.Status.CANCELLED},
    Trip.Status.IN_PROGRESS: {Trip.Status.COMPLETED},
    Trip.Status.COMPLETED: set(),
    Trip.Status.CANCELLED: set(),
}
FINISHED_STATUSES = {Trip.Status.COMPLETED, Trip.Status.CANCELLED}
ACTIVE_STATUSES = {
    Trip.Status.MATCHED,
    Trip.Status.DRIVER_ARRIVING,
    Trip.Status.IN_PROGRESS,
}


class InvalidTripTransition(Exception):
    pass


def create_trip(rider, pickup_location, dropoff_location):
    return Trip.objects.create(
        rider=rider,
        pickup_location=pickup_location,
        dropoff_location=dropoff_location,
    )


def match_trip(trip):
    with transaction.atomic():
        driver = (
            nearby_drivers(trip.pickup_location, km=MATCH_RADIUS_KM)
            .select_for_update()
            .first()
        )
        if driver is None:
            return trip

        driver.is_available = False
        driver.save(update_fields=["is_available"])
        trip.driver = driver
        trip.status = Trip.Status.MATCHED
        trip.save(update_fields=["driver", "status", "updated_at"])
    broadcast_trip_update(trip)
    return trip


def transition_trip(trip, new_status):
    current_status = Trip.Status(trip.status)
    target_status = Trip.Status(new_status)
    if target_status not in ALLOWED_TRANSITIONS[current_status]:
        raise InvalidTripTransition(
            f"Cannot move trip from {current_status.value} to {target_status.value}"
        )
    trip.status = target_status
    trip.save(update_fields=["status", "updated_at"])
    if target_status in FINISHED_STATUSES and trip.driver_id:
        trip.driver.is_available = True
        trip.driver.save(update_fields=["is_available"])
    broadcast_trip_update(trip)
    return trip


def trip_payload(trip):
    return {
        "id": trip.id,
        "status": trip.status,
        "driver_username": trip.driver.user.username if trip.driver_id else None,
    }


def broadcast_trip_update(trip):
    async_to_sync(get_channel_layer().group_send)(
        f"trip_{trip.id}",
        {"type": "trip_update", "payload": trip_payload(trip)},
    )


def broadcast_driver_location(driver):
    location = {"latitude": driver.location.y, "longitude": driver.location.x}
    for trip in Trip.objects.filter(driver=driver, status__in=ACTIVE_STATUSES):
        async_to_sync(get_channel_layer().group_send)(
            f"trip_{trip.id}",
            {
                "type": "trip_update",
                "payload": {"id": trip.id, "driver_location": location},
            },
        )
        