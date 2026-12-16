import logging
from time import perf_counter

from starlette.requests import Request
from starlette.responses import Response

from logos_cdi.abstract import AbstractContext
from logos_web.abstract import AbstractMiddleware


class LoggingMiddleware(AbstractMiddleware):

    def __init__(self, nested: str, logger: logging.Logger | None = None):
        super().__init__(nested)
        self.logger = logger or logging.getLogger('logos_web.middleware.logging')

    async def handle(self, context: AbstractContext, request: Request) -> Response:
        tic = perf_counter()
        try:
            response = await super().handle(context, request)
        except Exception:
            self.logger.exception(
                '%s %s - %.1fms - erro',
                request.method,
                request.url.path,
                (perf_counter() - tic) * 1000,
            )
            raise
        else:
            self.logger.info(
                '%s %s - %d - %.1fms',
                request.method,
                request.url.path,
                response.status_code,
                (perf_counter() - tic) * 1000,
            )
            return response
