import pytest
from pathlib import Path
from starlette.testclient import TestClient

from logos_cdi.application import Application
from logos_cli import CLIModule
from logos_web import WebModule
from logos_web.register import YamlRouteRegister


def make_app(middlewares=None, tmp_path=None, routes_yml=None):
    module = WebModule(middlewares=middlewares)
    app = Application(modules=[CLIModule(), module])
    return app


def test_yaml_route_register_loads_routes(tmp_path):
    routes_file = tmp_path / 'routes.yml'
    routes_file.write_text(
        'routes:\n'
        '  home:\n'
        '    path: /\n'
        '    methods: [GET]\n'
        '    endpoint: web.controller.page:home\n'
        '  health:\n'
        '    path: /health\n'
        '    methods: [GET, POST]\n'
        '    endpoint: web.controller.page:home\n',
        encoding='utf-8'
    )

    module = WebModule()
    original_define = module.define_context
    def define_context(context):
        ctx = original_define(context)
        from logos_cdi.container import Container
        from logos_cdi.resources import Service
        from logos_cdi.references import Decorated
        return ctx.nested(Container({
            'web.router_register': Service('logos_web.register.YamlRouteRegister', {
                'path': str(routes_file),
                'parent': Decorated(ctx),
            }),
        }))
    module.define_context = define_context

    app = Application(modules=[CLIModule(), module])
    server = app.get('web.server')
    client = TestClient(server)

    r1 = client.get('/')
    assert r1.status_code == 200
    assert r1.headers['content-type'].startswith('text/html')
    assert '<title>λogos' in r1.text

    r2 = client.get('/health')
    assert r2.status_code == 200

    r3 = client.post('/health')
    assert r3.status_code == 200


def test_yaml_endpoint_without_method_uses_reference(tmp_path):
    """Endpoint sem ':' vira Reference (recurso puro, deve ter .handle ou ser callable)."""
    register = YamlRouteRegister.__new__(YamlRouteRegister)
    ref = register._parse_endpoint('web.controller.page')
    from logos_cdi.references import Reference
    assert isinstance(ref, Reference)
    assert ref.resource_name == 'web.controller.page'

    method_ref = register._parse_endpoint('web.controller.page:home')
    from logos_cdi.references import Method
    assert isinstance(method_ref, Method)
    assert method_ref.resource_name == 'web.controller.page'
    assert method_ref.method_name == 'home'


def test_yaml_empty_file(tmp_path):
    routes_file = tmp_path / 'empty.yml'
    routes_file.write_text('', encoding='utf-8')
    register = YamlRouteRegister(str(routes_file))
    # Não deve lançar exceção com arquivo vazio
    class StubRouter:
        def add_route(self, *a, **kw):
            return self
    register.define_routes(StubRouter())


def test_yaml_route_name(tmp_path):
    """O name do YAML é passado pro Starlette (url_path_for funciona)."""
    routes_file = tmp_path / 'routes.yml'
    routes_file.write_text(
        'routes:\n'
        '  home:\n'
        '    path: /\n'
        '    methods: [GET]\n'
        '    endpoint: web.controller.page:home\n',
        encoding='utf-8'
    )

    module = WebModule()
    original_define = module.define_context
    def define_context(context):
        ctx = original_define(context)
        from logos_cdi.container import Container
        from logos_cdi.resources import Service
        from logos_cdi.references import Decorated
        return ctx.nested(Container({
            'web.router_register': Service('logos_web.register.YamlRouteRegister', {
                'path': str(routes_file),
                'parent': Decorated(ctx),
            }),
        }))
    module.define_context = define_context

    app = Application(modules=[CLIModule(), module])
    server = app.get('web.server')

    route = next(r for r in server.routes if r.path == '/')
    assert route.name == 'home'
    assert server.url_path_for('home') == '/'


def test_add_route_name_programmatic():
    """add_route aceita name programaticamente."""
    from logos_web.router import Router
    from logos_cdi.context import Context
    from logos_cdi.container import Container
    from logos_cdi.resources import Parameter
    from starlette.applications import Starlette

    server = Starlette()
    ctx = Context(Container({
        'web.middleware_resolver': Parameter(
            __import__('logos_web.middleware', fromlist=['MiddlewareResolver']).MiddlewareResolver([])
        ),
        'web.middleware': Parameter(
            __import__('logos_web.middleware', fromlist=['EndpointTerminal']).EndpointTerminal(
                __import__('logos_cdi.references', fromlist=['Method']).Method('web.controller.page', 'home')
            )
        ),
    }))
    router = Router(ctx, server)
    router.add_route('/teste', ['GET'], None, name='teste-route')

    route = next(r for r in server.routes if r.path == '/teste')
    assert route.name == 'teste-route'


def test_default_module_routes_yml():
    """O módulo padrão carrega o routes.yml empacotado e responde em /."""
    app = Application(modules=[CLIModule(), WebModule()])
    server = app.get('web.server')
    client = TestClient(server)
    response = client.get('/')
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/html')
    assert '<title>λogos' in response.text


class StatusController:
    """Endpoint de teste que retorna texto plano distinto do home."""

    async def show(self, request):
        from starlette.responses import PlainTextResponse
        return PlainTextResponse('status-ok')


def test_two_routes_return_their_own_values(tmp_path):
    """Duas rotas com endpoints diferentes: chamar uma depois da outra
    deve retornar o conteúdo próprio de cada uma, sem misturar."""
    routes_file = tmp_path / 'routes.yml'
    routes_file.write_text(
        'routes:\n'
        '  home:\n'
        '    path: /\n'
        '    methods: [GET]\n'
        '    endpoint: web.controller.page:home\n'
        '  status:\n'
        '    path: /status\n'
        '    methods: [GET]\n'
        '    endpoint: web.controller.status:show\n',
        encoding='utf-8'
    )

    module = WebModule()
    original_define = module.define_context
    def define_context(context):
        ctx = original_define(context)
        from logos_cdi.container import Container
        from logos_cdi.resources import Service
        from logos_cdi.references import Decorated
        return ctx.nested(Container({
            'web.router_register': Service('logos_web.register.YamlRouteRegister', {
                'path': str(routes_file),
                'parent': Decorated(ctx),
            }),
            'web.controller.status': Service('test_routes.StatusController', {}),
        }))
    module.define_context = define_context

    app = Application(modules=[CLIModule(), module])
    server = app.get('web.server')
    client = TestClient(server)

    r_home = client.get('/')
    assert r_home.status_code == 200
    assert r_home.headers['content-type'].startswith('text/html')
    assert '<title>λogos' in r_home.text

    r_status = client.get('/status')
    assert r_status.status_code == 200
    assert r_status.headers['content-type'].startswith('text/plain')
    assert r_status.text == 'status-ok'

    # Chamar na ordem inversa também deve manter os valores corretos
    r_status2 = client.get('/status')
    r_home2 = client.get('/')
    assert r_status2.text == 'status-ok'
    assert '<title>λogos' in r_home2.text


def test_hello_example_route():
    import json
    app = Application(modules=[CLIModule(), WebModule()])
    client = TestClient(app.get('web.server'))
    r = client.get('/api/v1/hello')
    assert r.status_code == 200
    assert r.headers['content-type'].startswith('application/json')
    data = json.loads(r.content)
    assert data['route'] == 'hello'
    assert data['endpoint'] == 'web.controller.hello:hello'
