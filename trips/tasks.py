import logging

from celery import shared_task

from trips.models import Trip
from trips.services import match_trip

logger = logging.getLogger(__name__)


@shared_task
def match_trip_task(trip_id):
    trip = Trip.objects.get(pk=trip_id)
    match_trip(trip)
    if trip.driver_id:
        logger.info("Trip %s matched with driver %s", trip.id, trip.driver_id)
        