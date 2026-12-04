from typing import Optional

from starlette.applications import Starlette
from logos_cdi.abstract import AbstractReference, AbstractContext
from logos_cdi.container import Container
from logos_cdi.resources import Parameter, Singleton
from logos_web.abstract import AbstractRouter
from logos_web.middleware import MiddlewareResolver, EndpointTerminal


class Router(AbstractRouter):

    def __init__(self, context: AbstractContext, server: Starlette):
        self.server = server
        self.context = context

    def make_handler(self, endpoint: AbstractReference):
        async def handler(request):
            ctx = self.context.nested(Container({
                'web.request': Parameter(request),
                'web.endpoint': Parameter(EndpointTerminal(endpoint))
            }))
            return await self.context.get('web.middleware_resolver').dispatch(ctx, request)
        return handler

    def add_route(self, path: str, methods: list[str], endpoint: AbstractReference, name: Optional[str] = None) -> 'Router':
        self.server.add_route(path, route=self.make_handler(endpoint), methods=methods, name=name)
        return self
