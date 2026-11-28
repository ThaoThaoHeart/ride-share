from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib.gis.geos import Point
from django.test import TransactionTestCase, override_settings
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User
from config.asgi import application
from trips.models import Trip

from asgiref.sync import sync_to_async
from channels.db import database_sync_to_async
from drivers.models import Driver
from trips.services import broadcast_driver_location, match_trip, transition_trip

PICKUP = Point(-73.9776, 40.7527, srid=4326)
DROPOFF = Point(-73.9654, 40.7829, srid=4326)


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
class TripConsumerTests(TransactionTestCase):
    def setUp(self):
        self.rider = User.objects.create_user(
            username="rider",
            password="testpass123",
            role=User.Role.RIDER,
        )
        self.stranger = User.objects.create_user(
            username="stranger",
            password="testpass123",
            role=User.Role.RIDER,
        )
        self.trip = Trip.objects.create(
            rider=self.rider,
            pickup_location=PICKUP,
            dropoff_location=DROPOFF,
        )
        driver_user = User.objects.create_user(
            username="driver",
            password="testpass123",
            role=User.Role.DRIVER,
        )
        self.driver = Driver.objects.create(
            user=driver_user,
            is_available=True,
            location=Point(-73.9770, 40.7530, srid=4326),
        )
        self.matched_trip = match_trip(
            Trip.objects.create(
                rider=self.rider,
                pickup_location=PICKUP,
                dropoff_location=DROPOFF,
            )
        )

    def token_for(self, user):
        return str(AccessToken.for_user(user))

    async def test_participant_receives_trip_updates(self):
        path = f"/ws/trips/{self.trip.id}/?token={self.token_for(self.rider)}"
        communicator = WebsocketCommunicator(application, path)
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        await get_channel_layer().group_send(
            f"trip_{self.trip.id}",
            {"type": "trip_update", "payload": {"status": "matched"}},
        )
        self.assertEqual(await communicator.receive_json_from(), {"status": "matched"})
        await communicator.disconnect()

    async def test_non_participant_is_rejected(self):
        path = f"/ws/trips/{self.trip.id}/?token={self.token_for(self.stranger)}"
        communicator = WebsocketCommunicator(application, path)
        connected, _ = await communicator.connect()
        self.assertFalse(connected)

    async def test_anonymous_connection_is_rejected(self):
        communicator = WebsocketCommunicator(application, f"/ws/trips/{self.trip.id}/")
        connected, _ = await communicator.connect()
        self.assertFalse(connected)

    async def test_status_change_is_broadcast_to_participants(self):
        path = f"/ws/trips/{self.matched_trip.id}/?token={self.token_for(self.rider)}"
        communicator = WebsocketCommunicator(application, path)
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        await database_sync_to_async(transition_trip)(
            self.matched_trip,
            Trip.Status.DRIVER_ARRIVING,
        )

        response = await communicator.receive_json_from()
        self.assertEqual(response["status"], Trip.Status.DRIVER_ARRIVING)
        await communicator.disconnect()

    async def test_driver_location_is_broadcast_to_participants(self):
        path = f"/ws/trips/{self.matched_trip.id}/?token={self.token_for(self.rider)}"
        communicator = WebsocketCommunicator(application, path)
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        await database_sync_to_async(broadcast_driver_location)(self.driver)

        response = await communicator.receive_json_from()
        self.assertAlmostEqual(response["driver_location"]["latitude"], 40.7530, places=4)
        await communicator.disconnect()
