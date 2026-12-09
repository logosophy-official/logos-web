import asyncio
import json

from starlette.responses import HTMLResponse
from starlette.testclient import TestClient

from logos_cdi.application import Application
from logos_cli import CLIModule
from logos_web import WebModule
from logos_web.controller import PageController
from logos_web.middleware import ExceptionHandlerMiddleware


class StubTemplating:
    """Templating mínimo: devolve HTML marcando o contexto recebido."""

    def __init__(self):
        self.last_context = None

    async def render_response(self, path, context, status_code=200, headers=None):
        self.last_context = context
        body = f"{path}|{context['error_type']}|{context['error_message']}|{len(context['traceback_lines'])}"
        return HTMLResponse(body, status_code=status_code)


class StubContext:
    def __init__(self, nested):
        self._nested = nested

    def get(self, name):
        return self._nested


class StubBoom:
    async def handle(self, context, request):
        raise RuntimeError("segredo interno: /caminho/do/arquivo.py")


def make_middleware(debug: bool, page=None) -> ExceptionHandlerMiddleware:
    return ExceptionHandlerMiddleware(nested='web.endpoint', debug=debug, page=page)


def test_debug_error_renders_template_with_traceback():
    templating = StubTemplating()
    middleware = make_middleware(debug=True, page=PageController(templating))
    response = asyncio.run(middleware.handle(StubContext(StubBoom()), None))
    assert response.status_code == 500
    assert response.headers['content-type'].startswith('text/html')
    assert '@web:error.html' in response.body.decode()
    assert templating.last_context['error_type'] == 'RuntimeError'
    assert 'segredo interno' in templating.last_context['error_message']
    tb = templating.last_context['traceback_lines']
    frames = [l for l in tb if l['kind'] == 'frame']
    assert frames and all(f['file'].endswith('.py') and f['line'].isdigit() and f['func'] for f in frames)
    assert any(l['kind'] == 'head' and 'Traceback' in l['raw'] for l in tb)
    assert any(l['kind'] == 'exc' and 'RuntimeError' in l['raw'] and 'segredo interno' in l['raw'] for l in tb)


def test_non_debug_error_returns_generic_json():
    middleware = make_middleware(debug=False)
    response = asyncio.run(middleware.handle(StubContext(StubBoom()), None))
    assert response.status_code == 500
    assert json.loads(response.body) == {"errors": {"server": ["Internal server error"]}}
    assert b"segredo" not in response.body
    assert b"arquivo.py" not in response.body


def test_not_found_catch_all_renders_404():
    app = Application(modules=[CLIModule(), WebModule()])
    client = TestClient(app.get('web.server'))
    response = client.get('/rota-inexistente')
    assert response.status_code == 404
    assert response.headers['content-type'].startswith('text/html')


def test_exception_middleware_in_chain_debug():
    app = Application(modules=[CLIModule(), WebModule(
        middlewares=['web.middleware.exception', 'web.middleware.logging'],
        debug=True,
    )])
    client = TestClient(app.get('web.server'))
    response = client.get('/rota-inexistente')
    assert response.status_code == 404


def test_starlette_debug_flag_follows_module():
    app = Application(modules=[CLIModule(), WebModule(debug=True)])
    assert app.get('starlette_instance').debug is True
    app = Application(modules=[CLIModule(), WebModule()])
    assert app.get('starlette_instance').debug is False
