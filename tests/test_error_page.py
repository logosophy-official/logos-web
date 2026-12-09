import asyncio
import json

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.testclient import TestClient

from logos_cdi.abstract import AbstractContext
from logos_cdi.application import AbstractModule, Application
from logos_cdi.container import Container
from logos_cdi.resources import Service
from logos_cli import CLIModule
from logos_web import WebModule


class StubTemplating:
    """Templating mínimo: devolve HTML marcando o contexto recebido."""

    def __init__(self):
        self.last_context = None

    async def render_response(self, path, context, status_code=200, headers=None):
        self.last_context = context
        body = f"{path}|{context['error_type']}|{context['error_message']}|{len(context['traceback_lines'])}"
        return HTMLResponse(body, status_code=status_code)


class Ctx:
    def __init__(self, nxt):
        self._next = nxt

    def get(self, name):
        return self._next


class Boom:
    async def handle(self, context, request):
        raise RuntimeError("segredo interno: /caminho/do/arquivo.py")


def make_middleware(debug: bool, page=None):
    from logos_web.middleware import ExceptionHandlerMiddleware
    return ExceptionHandlerMiddleware(nested='web.endpoint', debug=debug, page=page)


def make_debug_middleware(templating):
    from logos_web.controller import PageController
    return make_middleware(debug=True, page=PageController(templating, context=None))


def test_debug_error_renders_template_with_traceback():
    templating = StubTemplating()
    middleware = make_debug_middleware(templating)
    response = asyncio.run(middleware.handle(Ctx(Boom()), None))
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
    assert any(l['kind'] == 'code' for l in tb)


def test_non_debug_error_returns_generic_json():
    middleware = make_middleware(debug=False)
    response = asyncio.run(middleware.handle(Ctx(Boom()), None))
    assert response.status_code == 500
    assert json.loads(response.body) == {"errors": {"server": ["Internal server error"]}}
    assert b"segredo" not in response.body
    assert b"arquivo.py" not in response.body


def test_debug_false_without_page_still_generic():
    middleware = make_middleware(debug=False, page=StubPage())
    response = asyncio.run(middleware.handle(Ctx(Boom()), None))
    assert response.status_code == 500
    assert isinstance(response, JSONResponse)


class StubPage:
    async def error(self, request, error=None):
        return HTMLResponse('stub', status_code=500)


class ExplodingPageController:
    async def home(self, request: Request) -> HTMLResponse:
        raise RuntimeError("boom na home: detalhe sensivel.py")


class ExplodingModule(AbstractModule):
    def define_context(self, context: AbstractContext) -> AbstractContext:
        return context.nested(Container({
            'web.controller.page': Service('test_error_page.ExplodingPageController', {}),
        }))


def make_app(debug: bool) -> Application:
    return Application(modules=[
        CLIModule(),
        WebModule(debug=debug, middlewares=['web.middleware.exception', 'web.middleware.logging']),
        ExplodingModule(),
    ])


def test_debug_app_returns_stack_trace_page():
    client = TestClient(make_app(debug=True).get('web.server'))
    response = client.get('/')
    assert response.status_code == 500
    assert response.headers['content-type'].startswith('text/html')
    assert 'RuntimeError' in response.text
    assert 'boom na home' in response.text
    assert 'Traceback' in response.text
    assert 'detalhe sensivel.py' in response.text


def test_non_debug_app_returns_generic_500():
    client = TestClient(make_app(debug=False).get('web.server'))
    response = client.get('/')
    assert response.status_code == 500
    assert json.loads(response.content) == {"errors": {"server": ["Internal server error"]}}
    assert 'boom na home' not in response.text
    assert 'detalhe sensivel.py' not in response.text


def make_boom_app(debug: bool) -> Application:
    return Application(modules=[
        CLIModule(),
        WebModule(debug=debug, middlewares=['web.middleware.exception']),
    ])


def test_boom_route_debug_returns_stack_trace_page():
    client = TestClient(make_boom_app(debug=True).get('web.server'))
    response = client.get('/api/v1/boom')
    assert response.status_code == 500
    assert response.headers['content-type'].startswith('text/html')
    assert 'RuntimeError' in response.text
    assert 'exemplo de erro' in response.text
    assert 'Traceback' in response.text
    assert 'GET /api/v1/boom' in response.text


def test_boom_route_production_returns_generic_500():
    client = TestClient(make_boom_app(debug=False).get('web.server'))
    response = client.get('/api/v1/boom')
    assert response.status_code == 500
    assert json.loads(response.content) == {"errors": {"server": ["Internal server error"]}}
    assert 'exemplo de erro' not in response.text


def test_boom_post_json_shows_body_fields():
    client = TestClient(make_boom_app(debug=True).get('web.server'))
    response = client.post('/api/v1/boom', json={'nome': 'elielton', 'idade': 30})
    assert response.status_code == 500
    assert 'body do request · json' in response.text
    assert 'nome' in response.text
    assert 'elielton' in response.text
    assert 'idade' in response.text
    assert '30' in response.text


def test_boom_post_form_shows_body_fields():
    client = TestClient(make_boom_app(debug=True).get('web.server'))
    response = client.post('/api/v1/boom', data={'usuario': 'admin', 'senha': '123'})
    assert response.status_code == 500
    assert 'body do request · form' in response.text
    assert 'usuario' in response.text
    assert 'admin' in response.text
    assert 'senha' in response.text


def test_boom_get_has_no_body_section():
    client = TestClient(make_boom_app(debug=True).get('web.server'))
    response = client.get('/api/v1/boom')
    assert response.status_code == 500
    assert 'body do request' not in response.text


def test_unknown_route_returns_404_page():
    client = TestClient(make_boom_app(debug=False).get('web.server'))
    response = client.get('/rota/que/nao/existe')
    assert response.status_code == 404
    assert response.headers['content-type'].startswith('text/html')
    assert '404' in response.text
    assert 'GET /rota/que/nao/existe' in response.text


def test_unknown_post_route_returns_404_page():
    client = TestClient(make_boom_app(debug=False).get('web.server'))
    response = client.post('/api/v1/nao-existe', json={'a': 1})
    assert response.status_code == 404
    assert 'POST /api/v1/nao-existe' in response.text


def test_known_routes_still_work_with_catch_all():
    client = TestClient(make_boom_app(debug=False).get('web.server'))
    assert client.get('/api/v1/hello').status_code == 200
    assert client.get('/').status_code == 200
