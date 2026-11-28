from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User

# Browsers can't send an Authorization header on a WebSocket connection, so the token goes in the URL query string
@database_sync_to_async
def get_user_by_id(user_id):
    return User.objects.filter(pk=user_id).first() or AnonymousUser()


async def authenticate_scope(scope):
    token = parse_qs(scope["query_string"].decode()).get("token", [None])[0]
    if token is None:
        return AnonymousUser()
    try:
        access_token = AccessToken(token)
    except TokenError:
        return AnonymousUser()
    return await get_user_by_id(access_token["user_id"])


class JwtAuthMiddleware:
    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        scope["user"] = await authenticate_scope(scope)
        return await self.inner(scope, receive, send)
