import re
from importlib import metadata

from starlette.requests import Request
from starlette.responses import HTMLResponse

from logos_cdi.abstract import AbstractContext
from logos_cdi.resources import Parameter
from logos_web.abstract import AbstractTemplating


class HomeController:

    RESOURCE_PREFIXES = ('web.', 'cli.command:')
    _FRAME_RE = re.compile(r'^\s*File "(?P<file>.+?)", line (?P<line>\d+), in (?P<func>.+)$')

    def __init__(self, templating: AbstractTemplating, context: AbstractContext):
        self.templating = templating
        self.context = context

    @staticmethod
    def _version() -> str:
        try:
            return metadata.version('logos-web')
        except metadata.PackageNotFoundError:
            return 'dev'

    def _module_resources(self) -> list[dict[str, str]]:
        found: dict[str, str] = {}
        ctx: AbstractContext | None = self.context
        while ctx is not None:
            for name, resource in ctx.resources().items():
                if isinstance(resource, Parameter):
                    continue
                if name.startswith(self.RESOURCE_PREFIXES):
                    found.setdefault(name, type(resource).__name__)
            ctx = ctx.parent()
        return [{'name': name, 'kind': kind} for name, kind in sorted(found.items())]

    async def index(self, request: Request) -> HTMLResponse:
        context = {'resources': self._module_resources(), 'version': self._version()}
        return await self.templating.render_response('@web:home.html', context)

    async def not_found(self, request: Request) -> HTMLResponse:
        context = {'method': request.method, 'path': request.url.path}
        return await self.templating.render_response('@web:not_found.html', context, status_code=404)

    async def server_error(self, request: Request) -> HTMLResponse:
        try:
            raise RuntimeError('Erro de teste para renderizar página de erro 500')
        except Exception as error:
            context = {
                'error_type': type(error).__name__,
                'error_message': str(error),
                'method': request.method,
                'path': request.url.path,
                'traceback_lines': self._parse_traceback(error),
                'body_kind': None,
                'body_fields': [],
                'content_type': '',
            }
            return await self.templating.render_response('@web:error.html', context, status_code=500)

    def _parse_traceback(self, error: Exception) -> list[dict[str, str]]:
        import traceback

        lines = []
        for raw in traceback.format_exception(error):
            for line in raw.splitlines():
                frame = self._FRAME_RE.match(line)
                if frame:
                    lines.append({
                        'kind': 'frame',
                        'file': frame.group('file'),
                        'line': frame.group('line'),
                        'func': frame.group('func'),
                    })
                elif line.lstrip().startswith('File "'):
                    lines.append({'kind': 'frame', 'raw': line})
                elif line.startswith('Traceback'):
                    lines.append({'kind': 'head', 'raw': line})
                elif line.startswith((' ', '\t')):
                    lines.append({'kind': 'code', 'raw': line})
                else:
                    lines.append({'kind': 'exc', 'raw': line})
        return lines
