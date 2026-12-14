from starlette.requests import Request
from starlette.responses import Response, HTMLResponse

from logos_cdi.abstract import AbstractContext
from logos_web.abstract import AbstractMiddleware, AbstractTemplating


class ExceptionMiddleware(AbstractMiddleware):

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
        import traceback as tb_module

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
