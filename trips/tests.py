from unittest.mock import patch

from django.contrib.gis.geos import Point
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from drivers.models import Driver
from trips.models import Trip
from trips.services import (
    InvalidTripTransition,
    create_trip,
    match_trip,
    transition_trip,
)
from trips.tasks import match_trip_task

PICKUP = Point(-73.9776, 40.7527, srid=4326)
DROPOFF = Point(-73.9654, 40.7829, srid=4326)


def create_rider(username="rider"):
    return User.objects.create_user(
        username=username,
        password="testpass123",
        role=User.Role.RIDER,
    )


def create_driver(username, point, is_available=True):
    user = User.objects.create_user(
        username=username,
        password="testpass123",
        role=User.Role.DRIVER,
    )
    return Driver.objects.create(user=user, is_available=is_available, location=point)


class MatchTripTests(TestCase):
    def test_stays_requested_when_no_driver_is_nearby(self):
        trip = match_trip(create_trip(create_rider(), PICKUP, DROPOFF))
        self.assertEqual(trip.status, Trip.Status.REQUESTED)
        self.assertIsNone(trip.driver)

    def test_matches_the_closest_available_driver(self):
        create_driver("farther", Point(-73.9600, 40.7600, srid=4326))
        closer = create_driver("closer", Point(-73.9770, 40.7530, srid=4326))
        trip = match_trip(create_trip(create_rider(), PICKUP, DROPOFF))
        self.assertEqual(trip.status, Trip.Status.MATCHED)
        self.assertEqual(trip.driver, closer)

    def test_matched_driver_becomes_unavailable(self):
        closer = create_driver("closer", Point(-73.9770, 40.7530, srid=4326))
        match_trip(create_trip(create_rider(), PICKUP, DROPOFF))
        closer.refresh_from_db()
        self.assertFalse(closer.is_available)


class MatchTripTaskTests(TestCase):
    def test_task_matches_trip_to_nearest_driver(self):
        driver = create_driver("closer", Point(-73.9770, 40.7530, srid=4326))
        trip = create_trip(create_rider(), PICKUP, DROPOFF)
        match_trip_task(trip.id)
        trip.refresh_from_db()
        self.assertEqual(trip.driver, driver)


class TransitionTripTests(TestCase):
    def create_trip_with_status(self, status):
        return Trip.objects.create(
            rider=create_rider(),
            status=status,
            pickup_location=PICKUP,
            dropoff_location=DROPOFF,
        )

    def test_moves_matched_trip_to_driver_arriving(self):
        trip = self.create_trip_with_status(Trip.Status.MATCHED)
        transition_trip(trip, Trip.Status.DRIVER_ARRIVING)
        trip.refresh_from_db()
        self.assertEqual(trip.status, Trip.Status.DRIVER_ARRIVING)

    def test_rejects_skipping_a_status(self):
        trip = self.create_trip_with_status(Trip.Status.REQUESTED)
        with self.assertRaises(InvalidTripTransition):
            transition_trip(trip, Trip.Status.COMPLETED)

    def test_rejects_changes_after_completion(self):
        trip = self.create_trip_with_status(Trip.Status.COMPLETED)
        with self.assertRaises(InvalidTripTransition):
            transition_trip(trip, Trip.Status.CANCELLED)

    def test_allows_cancelling_before_pickup(self):
        trip = self.create_trip_with_status(Trip.Status.MATCHED)
        transition_trip(trip, Trip.Status.CANCELLED)
        trip.refresh_from_db()
        self.assertEqual(trip.status, Trip.Status.CANCELLED)

    def test_completing_trip_frees_driver(self):
        driver = create_driver("closer", Point(-73.9770, 40.7530, srid=4326))
        trip = match_trip(create_trip(create_rider(), PICKUP, DROPOFF))
        transition_trip(trip, Trip.Status.DRIVER_ARRIVING)
        transition_trip(trip, Trip.Status.IN_PROGRESS)
        transition_trip(trip, Trip.Status.COMPLETED)
        driver.refresh_from_db()
        self.assertTrue(driver.is_available)


class TripApiTests(APITestCase):
    def setUp(self):
        self.rider = create_rider()
        self.driver = create_driver("closer", Point(-73.9770, 40.7530, srid=4326))
        self.list_url = reverse("trip-list-create")
        self.request_body = {
            "pickup": {"latitude": 40.7527, "longitude": -73.9776},
            "dropoff": {"latitude": 40.7829, "longitude": -73.9654},
        }

    @patch("trips.views.match_trip_task.delay")
    def test_rider_request_returns_immediately_and_queues_matching(self, delay_mock):
        self.client.force_authenticate(self.rider)
        response = self.client.post(self.list_url, self.request_body, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], Trip.Status.REQUESTED)
        delay_mock.assert_called_once_with(response.data["id"])

    def test_driver_cannot_request_trip(self):
        self.client.force_authenticate(self.driver.user)
        response = self.client.post(self.list_url, self.request_body, format="json")
        self.assertEqual(response.status_code, 403)

    def test_rider_cannot_advance_trip(self):
        trip = match_trip(create_trip(self.rider, PICKUP, DROPOFF))
        self.client.force_authenticate(self.rider)
        response = self.client.post(
            reverse("trip-transition", args=[trip.id]),
            {"status": "driver_arriving"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_driver_gets_error_for_invalid_transition(self):
        trip = match_trip(create_trip(self.rider, PICKUP, DROPOFF))
        self.client.force_authenticate(self.driver.user)
        response = self.client.post(
            reverse("trip-transition", args=[trip.id]),
            {"status": "completed"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        