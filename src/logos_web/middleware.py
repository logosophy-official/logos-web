from typing import List

from starlette.requests import Request
from starlette.responses import Response, HTMLResponse
from time import time
import traceback as tb_module

from logos_cdi.abstract import AbstractContext, AbstractReference
from logos_web.abstract import AbstractEndpoint, AbstractMiddleware, AbstractTemplating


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


class ExceptionMiddleware(AbstractMiddleware):
    """Captura exceções do downstream e renderiza página de erro.

    Em modo debug, renderiza ``@web:error.html`` com stack trace completo.
    Fora do debug, retorna um 500 genérico sem detalhes.
    """

    def __init__(self, nested: str, templating: AbstractTemplating, debug: bool = False):
        super().__init__(nested)
        self.templating = templating
        self.debug = debug

    async def handle(self, context: AbstractContext, request: Request) -> Response:
        try:
            return await super().handle(context, request)
        except Exception as error:
            if not self.debug:
                return HTMLResponse('Internal Server Error', status_code=500)
            error_context = {
                'error_type': type(error).__name__,
                'error_message': str(error),
                'method': request.method,
                'path': request.url.path,
                'traceback_lines': self._parse_traceback(error),
                'body_kind': None,
                'body_fields': [],
                'content_type': '',
            }
            return await self.templating.render_response('@web:error.html', error_context, status_code=500)

    def _parse_traceback(self, error: Exception) -> list[dict]:
        import re
        frame_re = re.compile(r'^\s*File "(?P<file>.+?)", line (?P<line>\d+), in (?P<func>.+)$')
        lines = []
        for raw in tb_module.format_exception(error):
            for line in raw.splitlines():
                frame = frame_re.match(line)
                if frame:
                    lines.append({'kind': 'frame', 'file': frame.group('file'), 'line': frame.group('line'), 'func': frame.group('func')})
                elif line.lstrip().startswith('File "'):
                    lines.append({'kind': 'frame', 'raw': line})
                elif line.startswith('Traceback'):
                    lines.append({'kind': 'head', 'raw': line})
                elif line.startswith((' ', '\t')):
                    lines.append({'kind': 'code', 'raw': line})
                else:
                    lines.append({'kind': 'exc', 'raw': line})
        return lines
