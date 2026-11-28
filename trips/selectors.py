from django.db.models import Q

from trips.models import Trip
from trips.services import ACTIVE_STATUSES

def trips_for_rider(user):
    return (
        Trip.objects.filter(rider=user)
        .select_related("driver__user")
        .order_by("-requested_at")
    )


def trips_for_driver(user):
    return (
        Trip.objects.filter(driver__user=user)
        .select_related("rider")
        .order_by("-requested_at")
    )


def trips_for_participant(user):
    return Trip.objects.filter(Q(rider=user) | Q(driver__user=user)).select_related(
        "rider",
        "driver__user",
    )


def has_active_trip(user):
    return Trip.objects.filter(driver__user=user, status__in=ACTIVE_STATUSES).exists()
    