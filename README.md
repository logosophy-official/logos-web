# logos-web

Módulo do logos-cli: servidor web (Starlette + Uvicorn) registrado via CDI.

Gerado a partir de [logos-module-template](https://github.com/logosophy/logos-module-template).

## O que faz

Adiciona um servidor HTTP ao CLI `logos`, com rotas declarativas em YAML,
cadeia de middlewares e injeção de dependências via CDI:

```bash
logos server:run --host 127.0.0.1 --port 8000
```

## Estrutura

```
logos-web/
├── pyproject.toml                  # deps logos-cdi + logos-cli + starlette + uvicorn + pyyaml
├── main.py                         # expõe `app` (Application) — LOGOS_APP_URL=main:app
├── src/logos_web/
│   ├── __init__.py                 # LogosWebModule: registra recursos web.* e cli.command:server:run
│   ├── abstract.py                 # ABCs: AbstractRouter, AbstractRouteRegister, AbstractMiddleware, AbstractEndpoint
│   ├── register.py                 # YamlRouteRegister (rotas de YAML) + RouterRegister (cadeia via parent)
│   ├── router.py                   # Router concreto: add_route no Starlette com handler por request
│   ├── middleware.py               # MiddlewareResolver (FIFO) + EndpointTerminal + LoggingMiddleware
│   ├── factory.py                  # ServerFactory: generator que registra rotas no Starlette
│   ├── controller.py               # HomeController (GET / -> home page HTML em templates/home.html)
│   ├── commands.py                 # ServerRunCommand (cli.command:server:run -> uvicorn)
│   ├── asgi.py                     # app ASGI para uvicorn (logos_web.asgi:app)
│   ├── routes.yml                  # rotas padrão empacotadas (home -> /)
│   ├── templates/home.html         # home page servida em GET / (estilo django/wagtail)
│   └── skills/                     # skills do módulo (veja abaixo)
├── tests/
│   ├── conftest.py                 # fixture autouse limpando sys.argv
│   ├── test_routes.py              # YamlRouteRegister, rotas nomeadas, TestClient
│   ├── test_middleware.py          # cadeia FIFO, isolamento por request
│   └── test_module.py              # server:run: registro, argumentos, execute com mock
└── .github/workflows/ci.yml        # test (push/PR) + publish no Gemfury (tags v*)
```

## Fluxo de uma request

```
Request -> Starlette -> Router.make_handler(endpoint)
                          -> contexto filho por request (web.request, web.endpoint, resolver novo)
                          -> MiddlewareResolver.dispatch() consome a lista FIFO
                          -> cada middleware delega via super().handle()
                          -> lista esvazia -> EndpointTerminal chama o handler do endpoint
```

## Rotas (YAML)

`src/logos_web/routes.yml`:

```yaml
routes:
  home:
    path: /
    methods: [GET]                  # default: [GET]
    endpoint: web.controller.home:index   # "recurso:método" -> Method, só "recurso" -> Reference
```

Para adicionar rotas programaticamente, crie um `AbstractRouteRegister` e
registre como `web.router_register` com `parent=Decorated(context)` para
encadear após o YAML padrão. Veja a skill `logos-web-server`.

## Middlewares

Passe a lista de recursos no construtor do módulo (ordem FIFO):

```python
LogosWebModule(middlewares=['web.middleware.logging'])
```

Cada middleware estende `AbstractMiddleware` e recebe
`nested=Call('web.middleware_resolver', 'next', {})` — o `super().handle()`
delega ao próximo elo. Veja a skill `logos-web-middleware`.

## Desenvolvendo

```bash
uv lock              # gera o uv.lock (index privado do Fury)
uv sync --dev
uv run pytest -q     # 15 testes
logos server:run     # sobe o servidor em http://127.0.0.1:8000
```

> O index `https://pypi.fury.io/logosophy/` é privado: configure
> `UV_INDEX_FURY_USERNAME=<token>` (senha vazia) ou um `~/.netrc` com
> `machine pypi.fury.io`.

## Adicionando um endpoint

1. Crie o método no controller (`src/logos_web/controller.py`):

   ```python
   class MeuController:
       async def minha_acao(self, request: Request) -> Response:
           return Response('ok')
   ```

2. Registre no módulo (`src/logos_web/__init__.py`):

   ```python
   'web.controller.meu': Service('logos_web.controller.MeuController', {}),
   ```

3. Adicione a rota no `routes.yml`:

   ```yaml
   routes:
     minha-rota:
       path: /minha-rota
       methods: [GET, POST]
       endpoint: web.controller.meu:minha_acao
   ```

## Skills

- Skills **deste módulo** ficam em `src/logos_web/skills/<slug>/SKILL.md`
  (commitidas, empacotadas no wheel):
  - `logos-web` — visão geral do módulo
  - `logos-web-routes` — rotas YAML, registros encadeados, endpoint parsing
  - `logos-web-middleware` — cadeia FIFO de middlewares
  - `logos-web-server` — server:run, ServerFactory, rotas programáticas, ASGI
  - `logos-web-testing` — padrões de teste com TestClient e mocks
- Para usar no projeto: `logos collect:skills` copia as skills dos módulos da
  aplicação e do `logos-cdi` para `.agents/skills/<slug>/` — caminho padrão aberto
  (agentskills.io), descoberto automaticamente, **sem config**. As coletadas não
  são commitadas (`.agents/skills/` no `.gitignore`).

## Publicando

O CI publica no Gemfury ao pushar uma tag `v*`
(`git tag v0.1.0 && git push origin v0.1.0`), usando o secret `FURY_TOKEN`.
O job `test` usa o secret `FURY_READ_TOKEN` para ler o index privado.
