from time import time

from starlette.requests import Request
from starlette.responses import Response

from logos_cdi.abstract import AbstractContext
from logos_web.abstract import AbstractMiddleware


class LoggingMiddleware(AbstractMiddleware):

    async def handle(self, context: AbstractContext, request: Request) -> Response:
        tic = time()
        try:
            return await super().handle(context, request)
        finally:
            toc = time() - tic
            print(f'[logos-web] {request.method} {request.url.path} - {toc}')
