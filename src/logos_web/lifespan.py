from contextlib import asynccontextmanager
from typing import Mapping

from starlette.applications import Starlette

from logos_web.events import Event, EventDispatcher


class ServerLifespan:
    """Lifespan do servidor: publica ``server.started``/``server.stopped``.

    O boot e o teardown deixam de conhecer quem participa: módulos registram
    subscribers ``web.event_subscriber:<nome>`` e escutam os eventos que
    importam.
    """

    def __init__(self, events: EventDispatcher):
        self.events = events

    @asynccontextmanager
    async def __call__(self, app: Starlette):
        await self.events.publish(Event('server.started', {}))
        yield
        await self.events.publish(Event('server.stopped', {}))
