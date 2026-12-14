from typing import List

from starlette.requests import Request
from starlette.responses import Response

from logos_cdi.abstract import AbstractContext


class MiddlewareResolver:

    def __init__(self, middlewares: List[str], terminal: str = 'web.endpoint'):
        self.first_middleware = middlewares[0] if middlewares else terminal
        self.middlewares = list(middlewares[1:])
        self.terminal = terminal

    def next(self) -> str:
        if self.middlewares:
            return self.middlewares.pop(0)
        return self.terminal

    async def dispatch(self, context: AbstractContext, request: Request) -> Response:
        return await context.get(self.first_middleware).handle(context, request)
