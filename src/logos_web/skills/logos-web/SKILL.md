---
name: logos-web
description: Load when working on the logos-web module — a Starlette/Uvicorn web server wired via CDI. Covers routes (YAML), middleware chain, server factory, the server:run CLI command, and how to extend each layer.
---

# logos-web: servidor web via CDI

Módulo do logos-cli que adiciona um servidor web (Starlette + Uvicorn) ao CLI,
tudo registrado via CDI. O motor `logos-cli` não sabe nada de web — este pacote
registra recursos `web.*` e `cli.command:server:run` no container.

## Recursos registrados pelo LogosWebModule

```python
# src/logos_web/__init__.py — LogosWebModule.define_context()
'starlette_instance'       -> Parameter(Starlette(debug=True))
'cli.command:server:run'   -> Service('logos_web.commands.ServerRunCommand', {})
'web.middleware_resolver'  -> Singleton('logos_web.middleware.MiddlewareResolver', {'middlewares': [...]})
'web.middleware.logging'   -> Singleton('logos_web.middleware.LoggingMiddleware', {'nested': NextMiddlewareReference()})
'web.router_register'      -> Service('logos_web.register.YamlRouteRegister', {'path': '.../routes.yml', 'parent': Decorated(context)})
'web.router'               -> Service('logos_web.router.Router', {'context': CurrentContext(), 'server': Reference('starlette_instance')})
'web.server_factory'       -> Service('logos_web.factory.ServerFactory', {'router_register': ..., 'server': ..., 'router': ...})
'web.server'               -> Service(Method('web.server_factory', 'create'), {})
'web.controller.home'      -> Service('logos_web.controller.HomeController', {})
```

## Fluxo de inicialização

```
app.get('web.server')
  -> ServerFactory.create()  (generator)
       yield server                     <- Starlette vazio devolvido primeiro (quebra ciclo CDI)
       router_register.define_routes(router)  <- rotas registradas depois
```

O `create()` é generator de propósito: o CDI resolve `web.server` primeiro e
só depois registra as rotas, evitando dependência circular.

## Rotas via YAML

Arquivo padrão: `src/logos_web/routes.yml` (empacotado no wheel).

```yaml
routes:
  home:                              # name -> server.url_path_for('home')
    path: /
    methods: [GET]                   # default: [GET]
    endpoint: web.controller.home:index   # "recurso:método" -> Method, só "recurso" -> Reference
```

`YamlRouteRegister` (em `register.py`) lê o YAML e chama `router.add_route()`
para cada entrada. O campo `endpoint` aceita:

- `recurso:método` → `Method(resource, method)` — chama `getattr(recurso, método)`
- `recurso` → `Reference(resource)` — recurso puro

### Encadear múltiplos registros (Chain of Responsibility)

`YamlRouteRegister` e `RouterRegister` aceitam `parent`. O parent é chamado
**antes** de registrar as rotas do próprio registro:

```python
'web.router_register': Service('logos_web.register.YamlRouteRegister', {
    'path': str(self.dirname / 'routes.yml'),
    'parent': Decorated(context),   # delega ao contexto pai (permite override)
})
```

Para adicionar rotas de outro módulo, registre outro `YamlRouteRegister` com
`parent` apontando para o anterior.

## Cadeia de middlewares (FIFO)

```
Request -> Router.make_handler(endpoint)
             -> contexto filho por request com:
                web.request, web.endpoint (EndpointTerminal)
             -> resolver Singleton do contexto pai: dispatch(ctx, request)
                  -> context.get(first_middleware).handle(context, request)
                  -> cada middleware chama super().handle() -> context.get(self.nested).handle(...)
                  -> no fim da cadeia, cai no terminal 'web.endpoint'
```

- `MiddlewareResolver` é `Singleton`: o head fica em `first_middleware` e o
  resto da lista é consumido por `next()` (FIFO) apenas na instanciação dos
  middlewares. Cada middleware (também `Singleton`) recebe
  `nested=NextMiddlewareReference()`, que resolve o próximo elo uma única vez
  e guarda como string fixa — a cadeia persiste entre requests.
- `AbstractMiddleware.handle` (em `abstract.py`) delega:
  `return await context.get(self.nested).handle(context, request)`

### Adicionar um middleware

```python
# 1. Crie a classe em middleware.py (ou outro módulo):
class MeuMiddleware(AbstractMiddleware):
    async def handle(self, context, request):
        # antes do próximo elo
        response = await super().handle(context, request)
        # depois (pode modificar a response)
        return response

# 2. Registre no módulo como Singleton com NextMiddlewareReference:
from logos_web.reference import NextMiddlewareReference
'web.middleware.meu': Singleton('logos_web.middleware.MeuMiddleware', {
    'nested': NextMiddlewareReference()
})

# 3. Adicione à lista de middlewares do LogosWebModule:
LogosWebModule(middlewares=['web.middleware.logging', 'web.middleware.meu'])
```

## Adicionar um endpoint (controller)

```python
# src/logos_web/controller.py
from starlette.requests import Request
from starlette.responses import Response

class MeuController:
    async def minha_acao(self, request: Request) -> Response:
        return Response('ok')
```

Registre no módulo e referencie no YAML:

```python
'web.controller.meu': Service('logos_web.controller.MeuController', {})
```

```yaml
routes:
  minha-rota:
    path: /minha-rota
    methods: [GET, POST]
    endpoint: web.controller.meu:minha_acao
```

## Comando server:run

```bash
logos server:run --host 127.0.0.1 --port 8000 --workers 1 --reload
```

`ServerRunCommand` (em `commands.py`) instancia `uvicorn.Config(app='logos_web.asgi:app', ...)`
e roda `Server(config).run()`. O ASGI app está em `asgi.py`.

## Testes

```bash
uv run pytest -q
```

- `tests/test_routes.py` — YamlRouteRegister, parsing de endpoints, rotas nomeadas, módulo padrão
- `tests/test_middleware.py` — cadeia FIFO com resolver Singleton, TestClient do Starlette
- `tests/test_module.py` — registro do comando server:run, argumentos, execute com mock do Uvicorn

Padrão: monte `Application(modules=[CLIModule(), LogosWebModule(...)])` e use
`TestClient(app.get('web.server'))` para testar rotas end-to-end.

## Convenções

- Recursos web nomeados com prefixo `web.` (`web.router`, `web.server`, `web.controller.*`)
- `AbstractRouter.add_route` retorna `Self` para encadeamento fluente
- `AbstractRouteRegister.define_routes` sempre chama o parent primeiro
- Parent default no módulo: `Decorated(context)` — permite override por módulos posteriores
- Python >= 3.14, gerenciado com uv, publish no Gemfury privado (tags `v*`)
