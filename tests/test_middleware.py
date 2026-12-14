import pytest
from starlette.testclient import TestClient

from logos_cdi.application import Application
from logos_cdi.references import Call
from logos_cdi.container import Container
from logos_cdi.resources import Service
from logos_cli import CLIModule
from logos_web import WebModule
from logos_web.abstract import AbstractMiddleware


def make_app(middlewares=None, extra_services=None):
    module = WebModule(middlewares=middlewares, debug=True)
    if extra_services:
        original_define = module.define_context
        def define_context(context):
            ctx = original_define(context)
            return ctx.nested(Container(extra_services))
        module.define_context = define_context
    return Application(modules=[CLIModule(), module])


class HeaderMiddleware(AbstractMiddleware):
    async def handle(self, context, request):
        response = await super().handle(context, request)
        response.headers['X-Middleware'] = 'header'
        return response


def test_no_middleware_returns_home_html():
    app = make_app()
    server = app.get('web.server')
    client = TestClient(server)
    response = client.get('/')
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/html')
    assert 'λogos-web' in response.text


def test_logging_middleware_wraps_endpoint(capsys):
    app = make_app(middlewares=['web.middleware.logging'])
    server = app.get('web.server')
    client = TestClient(server)
    response = client.get('/')
    assert response.status_code == 200
    assert 'λogos-web' in response.text
    captured = capsys.readouterr()
    assert '[logos-web] GET /' in captured.out


def test_middleware_chain_order():
    """Verifica que o resolver consome a lista em ordem FIFO."""
    from logos_web.middleware.resolver import MiddlewareResolver

    resolver = MiddlewareResolver(['a', 'b', 'c'])
    assert resolver.first_middleware == 'a'
    assert resolver.next() == 'b'
    assert resolver.next() == 'c'
    assert resolver.next() == 'web.endpoint'
    assert resolver.next() == 'web.endpoint'


def test_two_middlewares_chain_in_order(capsys):
    """Logging (head) chama Header, que chama o endpoint. Ordem: log → header → response."""
    app = make_app(
        middlewares=['web.middleware.logging', 'web.middleware.header'],
        extra_services={
            'web.middleware.header': Service('test_middleware.HeaderMiddleware', {
                'nested': Call('web.middleware_resolver', 'next', {})
            }),
        }
    )
    server = app.get('web.server')
    client = TestClient(server)
    response = client.get('/')
    assert response.status_code == 200
    assert 'λogos-web' in response.text
    assert response.headers['X-Middleware'] == 'header'
    captured = capsys.readouterr()
    assert '[logos-web] GET /' in captured.out


def test_middleware_resolver_is_per_request():
    """Duas requests BGB não compartilham estado do resolver (lista não esvazia)."""
    app = make_app(middlewares=['web.middleware.logging'])
    server = app.get('web.server')
    client = TestClient(server)
    r1 = client.get('/')
    r2 = client.get('/')
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.text == r2.text
    assert 'λogos-web' in r1.text


class BoomEndpoint:
    async def handle(self, context, request):
        raise RuntimeError('boom!')


class StubTemplating:
    def __init__(self):
        self.last_path = None
        self.last_context = None
    async def render(self, path, context):
        self.last_path = path
        self.last_context = context
        return f'rendered:{path}'
    async def render_response(self, path, context, status_code=200, headers=None):
        from starlette.responses import HTMLResponse
        self.last_path = path
        self.last_context = context
        return HTMLResponse(f'rendered:{path}:{status_code}', status_code=status_code)


def test_exception_middleware_captures_error_in_debug():
    """Em debug, exceção downstream vira página de erro renderizada."""
    import asyncio
    from starlette.requests import Request
    from logos_web.middleware.exception import ExceptionMiddleware
    from logos_cdi.context import Context
    from logos_cdi.container import Container
    from logos_cdi.resources import Parameter

    templating = StubTemplating()

    class FailingNext:
        async def handle(self, context, request):
            raise RuntimeError('boom!')

    ctx = Context(Container({
        'next': Parameter(FailingNext()),
        'web.templating': Parameter(templating),
    }))
    mw = ExceptionMiddleware('next', templating, debug=True)

    scope = {'type': 'http', 'method': 'GET', 'path': '/test', 'headers': []}
    request = Request(scope)
    response = asyncio.run(mw.handle(ctx, request))
    assert response.status_code == 500
    assert templating.last_path == '@web:error.html'
    assert templating.last_context['error_type'] == 'RuntimeError'
    assert templating.last_context['error_message'] == 'boom!'


def test_exception_middleware_returns_generic_500_without_debug():
    """Fora do debug, exceção vira 500 genérico sem detalhes."""
    import asyncio
    from starlette.requests import Request
    from logos_web.middleware.exception import ExceptionMiddleware
    from logos_cdi.context import Context
    from logos_cdi.container import Container
    from logos_cdi.resources import Parameter

    templating = StubTemplating()

    class FailingNext:
        async def handle(self, context, request):
            raise ValueError('segredo interno')

    ctx = Context(Container({'next': Parameter(FailingNext())}))
    mw = ExceptionMiddleware('next', templating, debug=False)

    scope = {'type': 'http', 'method': 'GET', 'path': '/test', 'headers': []}
    request = Request(scope)
    response = asyncio.run(mw.handle(ctx, request))
    assert response.status_code == 500
    assert b'Internal Server Error' in response.body
    assert templating.last_path is None
