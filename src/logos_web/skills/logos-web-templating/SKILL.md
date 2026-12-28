---
name: logos-web-templating
description: Load when creating template modules, template loaders, per-request (runtime) templates or modules, or working on the logos-web templating engine — Jinja2 sandboxed rendering with app-level and request-level templates/modules via CDI.
---

# logos-web: templating (Jinja2 sandboxado)

Sistema de templates do logos-web: Jinja2 em sandbox, com templates e módulos
em dois níveis — **da aplicação** (registrados no container, vivem para sempre)
e **por request** (registrados no contexto da requisição, carregados a cada
request). Tudo resolvido via CDI, sem configuração: quem registra um recurso
`web.template_module:*` ou `web.template_loader:*` entra no render.

## Arquitetura

```
web.template_loader:<nome>           loaders da app (Group -> TemplateLoader composto)
web.template_loader.request:<nome>   loaders por request (Group no contexto do request)
web.template_module:<nome>           módulos de funções (app E request: mesmo prefixo)
        │
web.environment.application          SandboxedTemplateEnvironment (singleton)
        │                              env base: sandbox + templates da app + LRU de overlays
web.templating.inner                 Jinja2Templating (por request)
        │                              base + modules (Group) + loaders (Group request)
web.templating.decorated             ContextTransformingTemplating (só em debug: valida tipos)
web.templating.chain                 RequestDataTemplating (injeta 'request' no context)
web.templating                       -> web.templating.chain
```

Fluxo do render (`Jinja2Templating.render`):

1. `get_env()`: sem loaders extras → env base; com loaders → overlay do env
   base com os templates extras, cacheado por conjunto de loaders (LRU de 128).
2. `get_globals()`: módulos viram globals (`FrozenNamespace` de `FrozenFunction`).
3. Rejeita chaves do context que colidam com globals (`range`, nomes de módulos,
   `request`) — `ValueError` com o nome do conflito.
4. `render_async({**globals, **context})` — globals de módulo são injetados
   por render, nunca gravados no env compartilhado.

## Segurança (não relaxar)

- `SandboxedEnvironment` + `StrictUndefined` + autoescape sempre ligado.
- Filtros `safe`, `xmlattr` e `urlize` removidos do env.
- `range` substituído por `safe_range` (teto de 10.000 iterações).
- Funções de módulo ficam em `FrozenNamespace`/`FrozenFunction`: somente
  leitura, sem acesso a atributos com `_` (bloqueia `__globals__` etc.).
- `ContextTransformingTemplating` (só `debug=True`): rejeita objetos arbitrários
  no context — só `str`, `int`, `float`, `bool`, `None`, `Markup` e
  `AbstractSafeContextValue` passam. Em produção não valida (performance).

## Criar módulo e templates da aplicação

Módulo = classe com `define_functions()` retornando `{nome: callable}`.
Funções sync e async são aceitas (o Jinja async aguarda coroutines).

```python
from logos_web.abstract import AbstractTemplateModule

class CatalogModule(AbstractTemplateModule):
    def define_functions(self):
        return {'featured': self.featured}

    async def featured(self, limit: int = 5) -> list:
        return await self.repo.featured(limit)
```

Registro no seu módulo (depois do `WebModule` na lista de modules):

```python
builder.add_singleton('web.template_module:catalog', 'app.catalog.CatalogModule', {...}) \
       .add_singleton('web.template_loader:catalog', 'logos_web.templating.loaders.DirectoryTemplateLoader', {
           'path': self.dirname / 'templates' / 'catalog'
       })
```

Nos templates, as funções viram namespace: `{{ catalog.featured(3) }}`. Os
templates do loader entram com prefixo `@catalog:<caminho>` (o `TemplateLoader`
composto prefixa pelo nome do recurso). Template da app pode estender outro:
`{% extends "@web:base.html" %}`.

## Criar módulo e templates por request (runtime)

Registre `web.template_loader.request:<nome>` e/ou
`web.template_module:<nome>` num container aninhado **ao contexto do request**.
Duas formas:

**1. Middleware** — para dar templates/módulos a todos os requests que passam
por ele (plugin, multi-tenant, tema por host):

```python
from logos_cdi.container import Container
from logos_cdi.resources import Parameter
from logos_web.abstract import AbstractMiddleware

class PluginAssetsMiddleware(AbstractMiddleware):
    async def handle(self, context, request):
        ctx = context.nested(Container({
            'web.template_loader.request:painel': Parameter(MeuLoader(...)),
            'web.template_module:painel': Parameter(MeuModule(...)),
        }))
        return await context.get(self.nested).handle(ctx, request)
```

**2. Endpoint** — para um caso pontual: crie o contexto aninhado com os
recursos e resolva `web.templating` a partir dele.

O template do request entra como `@painel:<caminho>` e pode usar funções de
módulos dos dois níveis (`{{ catalog.featured() }}`, `{{ painel.badge() }}`) e
estender templates da app. O contexto do request enxerga os da aplicação
(Group caminha a cadeia de pais); o contrário nunca acontece.

Custo consciente: loaders por request são objetos novos → o overlay é
recompilado a cada request (o cache LRU só reaproveita quando o mesmo
conjunto de loaders reaparece). Para templates que não mudam por request,
prefira o nível aplicação.

## Variáveis disponíveis nos templates

- Funções dos módulos registrados (namespaces pelo nome do recurso).
- `request` (injetado por `RequestDataTemplating`): dicionário com `method`,
  `path` e `query_params` — `{{ request.query_params.q }}`.
- Em debug, `web` (`WebTemplateModule`): `url_for(name, **params)`,
  `render(path, context)` (assíncrona), `build_url_params(url, **kwargs)`.

## Testando

- `Application.__init__` constrói o contexto uma única vez: para acrescentar
  recursos, passe um módulo extra na lista de `modules` — sobrescrever
  `app.define_context` depois **não tem efeito**.
- Padrão em `tests/test_templating.py`: `ExtraModule(Container({...}))` na
  lista de modules; contexto do request simulado com
  `app.get('web.router').context.nested(Container({'web.request': Parameter(req), ...}))`;
  resolver `web.templating` desse contexto e chamar `render` com `asyncio.run`.
- Para ponta a ponta, middleware de teste + `TestClient(app.get('web.server'))`.

## Armadilhas

- Nome de módulo vira global reservado: `render(..., {'catalog': ...})` levanta
  `ValueError`. O mesmo vale para `range` e `request`.
- `DirectoryTemplateLoader` cacheia para sempre — é o comportamento desejado
  para templates da aplicação; não use para conteúdo que muda em runtime.
- Trocar `modules`/`loaders` de um `Jinja2Templating` já resolvido afeta só os
  renders seguintes (globals são calculados por render; o env é cacheado).
- `web.render()` é assíncrona: declare `async def` e use `await` nela.
