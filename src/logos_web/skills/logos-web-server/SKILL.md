---
name: logos-web-server
description: Load when starting or configuring the logos-web server — the server:run CLI command, ServerFactory generator pattern, ASGI app, Uvicorn config, and the web.server / starlette_instance CDI resources.
---

# logos-web: servidor (server:run + ASGI)

O módulo expõe um servidor Uvicorn via comando CLI e um app ASGI para produção.

## Comando CLI

```bash
logos server:run                          # defaults: --host 127.0.0.1 --port 8000 --workers 1
logos server:run --host 0.0.0.0 --port 9000 --workers 4 --reload
```

`ServerRunCommand` (em `src/logos_web/commands.py`):

```python
class ServerRunCommand(AbstractCommand):
    def define_arguments(self, parser):
        parser.add_argument('--port', type=int, default=8000)
        parser.add_argument('--host', type=str, default='127.0.0.1')
        parser.add_argument('--workers', type=int, default=1)
        parser.add_argument('--reload', action='store_true')
        super().define_arguments(parser)

    def execute(self):
        config = Config(app='logos_web.asgi:app', host=..., port=..., ...)
        Server(config).run()
```

## App ASGI

`src/logos_web/asgi.py`:

```python
from main import app as container
app = container.get('web.server')
```

Aponta para `logos_web.asgi:app` — usado pelo Uvicorn em produção e pelo TestClient nos testes.

## Recursos CDI do servidor

| Recurso | Tipo | Descrição |
|---|---|---|
| `starlette_instance` | `Parameter(Starlette(debug=True))` | Instância crua do Starlette |
| `web.router` | `Service(Router, ...)` | Router concreto que adiciona rotas ao Starlette |
| `web.router_register` | `Service(YamlRouteRegister, ...)` | Carrega rotas do YAML |
| `web.server_factory` | `Service(ServerFactory, ...)` | Factory que conecta register + router + server |
| `web.server` | `Method('web.server_factory', 'create')` | Starlette com rotas registradas |

## ServerFactory (generator pattern)

```python
from logos_web.factory import ServerFactory

class ServerFactory:
    def __init__(self, router_register, router, server):
        self.router_register = router_register
        self.router = router
        self.server = server

    def create(self, parameters):
        yield self.server                          # 1. devolve o Starlette vazio
        self.router_register.define_routes(self.router)  # 2. registra as rotas depois
```

O `yield` antes de registrar as rotas quebra o ciclo de dependência CDI:
o recurso `web.server` pode ser resolvido (e injetado em outros lugares)
antes que as rotas sejam carregadas.

## Router (Starlette concreto)

```python
from logos_web.router import Router

router = Router(context, starlette_server)
router.add_route('/path', ['GET'], Method('web.controller.home', 'index'), name='home')
```

`add_route` cria um handler assíncrono que, por request:

1. Pega `web.middleware_resolver` do contexto
2. Cria um contexto filho com `web.request`, `web.endpoint`, e um `MiddlewareResolver` novo (lista copiada)
3. Despacha a cadeia de middlewares

Retorna `self` para encadeamento fluente.

## Rotas programáticas

Além do YAML, rotas podem ser adicionadas via código de duas formas:

### 1.Direto no Router (fora do CDI)

Útil em testes ou scripts onde você já tem uma instância do `Router`:

```python
from logos_cdi.references import Method, Reference
from logos_web.router import Router

router.add_route('/api/status', ['GET'], Method('web.controller.api', 'status'), name='status')
router.add_route('/api/data', ['POST'], Reference('web.controller.api'), name='data')
```

Assinatura: `add_route(path, methods, endpoint, name=None) -> Self`

- `endpoint` é um `AbstractReference` (`Method` ou `Reference`)
- `methods` é uma lista de strings (`['GET']`, `['GET', 'POST']`, etc.)
- `name` é opcional — quando informado, fica disponível via `server.url_path_for(name)`

### 2. Via AbstractRouteRegister customizado (forma idiomática no CDI)

Crie uma classe que implementa `AbstractRouteRegister` e registre como
`web.router_register` com `parent` encadeando o registro anterior:

```python
from logos_cdi.references import Method
from logos_web.abstract import AbstractRouter
from logos_web.register import RouterRegister

class MyRouteRegister(RouterRegister):

    def define_routes(self, router: AbstractRouter) -> AbstractRouter:
        router = super().define_routes(router)   # chama o parent primeiro
        return router.add_route('/api/status', ['GET'], Method('web.controller.api', 'status'), name='status') \
                   .add_route('/api/data', ['POST'], Method('web.controller.api', 'create'), name='create')
```

Registre no módulo (encadeando após o registro YAML padrão):

```python
class MeuModule(AbstractModule):
    def define_context(self, context):
        ctx = context.nested(Container({
            'web.router_register': Service('meu_pacote.register.MyRouteRegister', {
                'parent': Decorated(context),   # chama o YamlRouteRegister padrão antes
            }),
        }))
        return ctx
```

A ordem de execução será: rotas do YAML padrão → rotas programáticas do `MyRouteRegister`.

## main.py (desenvolvimento local)

```python
from logos_cdi.application import Application
from logos_cli import CLIModule
from logos_web import LogosWebModule

app = Application(modules=[
    CLIModule(),
    LogosWebModule(middlewares=['web.middleware.logging']),
])
```

Usado com `LOGOS_APP_URL=main:app logos server:run`.

## Testes

- `tests/test_module.py::test_server_run_command_execute_calls_uvicorn` — mocka `uvicorn.Server`, verifica que `Config` recebe `app='logos_web.asgi:app'` e a porta correta, e que `run()` é chamado
- `tests/test_module.py::test_server_run_command_default_arguments` — defaults do argparse
- `tests/test_routes.py` — usa `TestClient(app.get('web.server'))` para testar rotas end-to-end
