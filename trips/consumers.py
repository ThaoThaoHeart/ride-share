from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from trips.selectors import trips_for_participant

REJECTED_CLOSE_CODE = 4003

#View for handling WebSocket connections related to trips
class TripConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope["user"]
        self.trip_id = self.scope["url_route"]["kwargs"]["trip_id"]
        if not user.is_authenticated or not await self.is_participant(user):
            await self.close(code=REJECTED_CLOSE_CODE)
            return
        self.group_name = f"trip_{self.trip_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def trip_update(self, event):
        await self.send_json(event["payload"])

    @database_sync_to_async
    def is_participant(self, user):
        return trips_for_participant(user).filter(pk=self.trip_id).exists()