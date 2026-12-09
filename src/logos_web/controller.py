import html
import json
import re
import traceback
from typing import Any

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse

from logos_web.abstract import AbstractTemplating


class HomeController:
    """Serve a home page renderizada via Jinja2 (@web:home.html)."""

    def __init__(self, templating: AbstractTemplating):
        self.templating = templating

    async def index(self, request: Request) -> HTMLResponse:
        return await self.templating.render_response('@web:home.html', {})


class PageController:
    """Páginas de erro do módulo em um só controller.

    - ``not_found`` é o catch-all ``/{full_path:path}``: renderiza @web:not_found.html.
    - ``error`` renderiza @web:error.html com o traceback estruturado e o
      body do request — usado pelo ExceptionHandlerMiddleware em modo debug.
    """

    _FRAME_RE = re.compile(r'^\s*File "(?P<file>.+?)", line (?P<line>\d+), in (?P<func>.+)$')

    def __init__(self, templating: AbstractTemplating):
        self.templating = templating

    async def not_found(self, request: Request) -> HTMLResponse:
        context = {'path': request.url.path, 'method': request.method}
        return await self.templating.render_response('@web:not_found.html', context, status_code=404)

    async def error(self, request: Request, error: Exception) -> HTMLResponse:
        context = {
            'error_type': type(error).__name__,
            'error_message': html.escape(str(error)),
            'traceback_lines': self._parse_traceback(error),
            'method': request.method if request is not None else '',
            'path': request.url.path if request is not None else '',
            **(await self._request_body(request)),
        }
        return await self.templating.render_response('@web:error.html', context, status_code=500)

    def _parse_traceback(self, error: Exception) -> list[dict[str, str]]:
        """Classifica as linhas do traceback para renderização estruturada."""
        lines = []
        for raw in traceback.format_exception(error):
            for line in raw.splitlines():
                frame = self._FRAME_RE.match(line)
                if frame:
                    lines.append({
                        'kind': 'frame',
                        'file': html.escape(frame.group('file')),
                        'line': frame.group('line'),
                        'func': html.escape(frame.group('func')),
                    })
                elif line.lstrip().startswith('File "'):
                    lines.append({'kind': 'frame', 'raw': html.escape(line)})
                elif line.startswith('Traceback'):
                    lines.append({'kind': 'head', 'raw': html.escape(line)})
                elif line.startswith((' ', '\t')):
                    lines.append({'kind': 'code', 'raw': html.escape(line)})
                else:
                    lines.append({'kind': 'exc', 'raw': html.escape(line)})
        return lines

    async def _request_body(self, request: Request) -> dict[str, Any]:
        """Extrai o body de um POST/PUT/PATCH como campos nomeados."""
        empty = {'body_kind': None, 'body_fields': [], 'content_type': ''}
        if request is None or request.method not in ('POST', 'PUT', 'PATCH'):
            return empty
        content_type = request.headers.get('content-type', '')
        raw = await request.body()
        if not raw:
            return {**empty, 'content_type': content_type}
        if 'application/json' in content_type:
            try:
                data = json.loads(raw)
            except ValueError:
                return {'body_kind': 'raw', 'body_fields': [{'name': '(json inválido)', 'value': html.escape(raw.decode('utf-8', 'replace'))}], 'content_type': content_type}
            if isinstance(data, dict):
                fields = [{'name': html.escape(str(k)), 'value': html.escape(json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v)} for k, v in data.items()]
            else:
                fields = [{'name': '(json)', 'value': html.escape(json.dumps(data, ensure_ascii=False))}]
            return {'body_kind': 'json', 'body_fields': fields, 'content_type': content_type}
        if 'application/x-www-form-urlencoded' in content_type or 'multipart/form-data' in content_type:
            form = await request.form()
            fields = [{'name': html.escape(str(k)), 'value': html.escape(str(v))} for k, v in form.multi_items()]
            return {'body_kind': 'form', 'body_fields': fields, 'content_type': content_type}
        return {'body_kind': 'raw', 'body_fields': [{'name': '(body)', 'value': html.escape(raw.decode('utf-8', 'replace'))}], 'content_type': content_type}
