from typing import List

from starlette.requests import Request
from starlette.responses import Response
from time import time

from logos_cdi.abstract import AbstractContext, AbstractReference
from logos_web.abstract import AbstractEndpoint, AbstractMiddleware


class EndpointTerminal(AbstractEndpoint):
    """Último elo da cadeia: resolve e chama o endpoint real da rota."""

    def __init__(self, endpoint: AbstractReference):
        self.endpoint = endpoint

    async def handle(self, context: AbstractContext, request: Request) -> Response:
        handler = self.endpoint.get(context, 'handler')
        return await handler(request)


class MiddlewareResolver:
    """Despacha a cadeia de middlewares em ordem FIFO.

    O resolver é ``Singleton``: o head fica em ``first_middleware`` e o resto
    da lista em ``middlewares``. O ``dispatch`` entra pelo head; cada middleware
    (também ``Singleton``) recebe ``nested=NextMiddlewareReference()``, que resolve
    ``next()`` uma única vez na instanciação e guarda o próximo elo como string
    fixa. Assim a cadeia persiste entre requests sem recriar o resolver.
    """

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


class LoggingMiddleware(AbstractMiddleware):
    """Middleware de exemplo: loga método e path antes de delegar ao próximo elo."""

    async def handle(self, context: AbstractContext, request: Request) -> Response:
        tic = time()
        try:
            return await super().handle(context, request)
        finally:
            toc = time() - tic
            print(f'[logos-web] {request.method} {request.url.path} - {toc}')
