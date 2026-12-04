---
name: logos-web-testing
description: Load when writing tests for logos-web — mounting Application with CLIModule + LogosWebModule, using Starlette TestClient against web.server, mocking Uvicorn, testing YamlRouteRegister in isolation, and middleware chain tests.
---

# logos-web: testes

Padrão: montar a aplicação real via CDI e usar `TestClient` do Starlette contra
`app.get('web.server')`. Para testes unitários de registro, instanciar as classes
diretamente com stubs.

## Setup básico

```python
import pytest
from starlette.testclient import TestClient
from logos_cdi.application import Application
from logos_cli import CLIModule
from logos_web import LogosWebModule

def make_app(middlewares=None):
    return Application(modules=[CLIModule(), LogosWebModule(middlewares=middlewares)])

def test_rota_responde():
    app = make_app()
    server = app.get('web.server')
    client = TestClient(server)
    response = client.get('/')
    assert response.status_code == 200
    assert response.text == 'Hello, World!'
```

## Testar rotas de um YAML customizado (tmp_path)

```python
def test_yaml_customizado(tmp_path):
    routes_file = tmp_path / 'routes.yml'
    routes_file.write_text(
        'routes:\n'
        '  home:\n'
        '    path: /\n'
        '    methods: [GET]\n'
        '    endpoint: web.controller.home:index\n',
        encoding='utf-8'
    )

    module = LogosWebModule()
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
    client = TestClient(app.get('web.server'))
    assert client.get('/').status_code == 200
```

## Testar YamlRouteRegister isolado (sem CDI)

```python
from logos_web.register import YamlRouteRegister

def test_parse_endpoint():
    register = YamlRouteRegister.__new__(YamlRouteRegister)  # sem __init__
    from logos_cdi.references import Reference, Method
    assert isinstance(register._parse_endpoint('web.controller.home'), Reference)
    m = register._parse_endpoint('web.controller.home:index')
    assert isinstance(m, Method)
    assert m.resource_name == 'web.controller.home'
    assert m.method_name == 'index'

def test_arquivo_vazio(tmp_path):
    f = tmp_path / 'empty.yml'
    f.write_text('', encoding='utf-8')
    register = YamlRouteRegister(str(f))

    class StubRouter:
        def add_route(self, *a, **kw):
            return self

    register.define_routes(StubRouter())  # não deve levantar
```

## Testar middlewares

```python
def test_middleware_chain():
    app = make_app(middlewares=['web.middleware.logging'])
    client = TestClient(app.get('web.server'))
    r1 = client.get('/')
    r2 = client.get('/')   # segunda request não deve falhar (lista por request)
    assert r1.status_code == r2.status_code == 200
```

Para middleware customizado, registre um serviço extra no módulo (mesmo padrão
de override do `define_context` acima) e adicione à lista de middlewares.

## Testar o comando server:run (mock do Uvicorn)

```python
import sys

def test_server_run_execute(monkeypatch):
    calls = {}
    class FakeServer:
        def __init__(self, config):
            calls['config'] = config
        def run(self):
            calls['ran'] = True

    monkeypatch.setattr('logos_web.commands.Server', FakeServer)
    monkeypatch.setattr(sys, 'argv', ['logos', 'server:run', '--port', '7777'])

    app = make_app()
    app.get('cli.command').execute()

    assert calls['ran'] is True
    assert calls['config'].port == 7777
    assert calls['config'].app == 'logos_web.asgi:app'
```

## Fixture autouse (conftest.py)

```python
@pytest.fixture(autouse=True)
def clean_argv(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['logos'])
```

Todo teste que usa `app.get('cli.command').execute()` depende desse fixture
para não herdar argumentos do pytest.

## Resumo dos arquivos de teste

| Arquivo | Cobre |
|---|---|
| `tests/test_routes.py` | YamlRouteRegister, parsing de endpoints, rotas nomeadas, módulo padrão |
| `tests/test_middleware.py` | Cadeia FIFO, isolamento por request, TestClient |
| `tests/test_module.py` | Registro do server:run, argumentos, execute com mock |
| `tests/conftest.py` | Fixture autouse limpando `sys.argv` |

Rode com `uv run pytest -q`.
