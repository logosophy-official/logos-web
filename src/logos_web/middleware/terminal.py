from starlette.requests import Request
from starlette.responses import Response

from logos_cdi.abstract import AbstractContext, AbstractReference
from logos_web.abstract import AbstractEndpoint


class EndpointTerminal(AbstractEndpoint):

    def __init__(self, endpoint: AbstractReference):
        self.endpoint = endpoint

    async def handle(self, context: AbstractContext, request: Request) -> Response:
        handler = self.endpoint.get(context, 'handler')
        return await handler(request)
