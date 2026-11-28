from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib.gis.geos import Point
from django.test import TransactionTestCase, override_settings
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User
from config.asgi import application
from trips.models import Trip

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
        