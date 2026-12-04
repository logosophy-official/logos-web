---
name: logos-web-middleware
description: Load when adding or ordering middlewares in logos-web — the FIFO MiddlewareResolver chain, AbstractMiddleware delegation via nested/NextMiddlewareReference, singleton resolver with frozen chain, and EndpointTerminal.
---

# logos-web: cadeia de middlewares

Middlewares formam uma cadeia FIFO. Cada middleware recebe o próximo elo via
injeção CDI e delega chamando `super().handle()`. Tanto o resolver quanto os
middlewares são registrados como `Singleton` — a cadeia é "congelada" na
primeira resolução e reutilizada entre requests.

## Como funciona

```
Request -> Router.make_handler(endpoint)
             -> cria contexto filho por request com:
                web.request  = Parameter(request)
                web.endpoint = Parameter(EndpointTerminal(endpoint))
             -> resolver.dispatch(ctx, request)   # resolver Singleton do contexto pai
                  -> ctx.get(first_middleware).handle(ctx, request)
                  -> cada middleware chama super().handle() que chama ctx.get(self.nested).handle(...)
                  -> self.nested é o próximo elo (string fixa resolvida uma vez)
                  -> no fim da cadeia, cai no terminal 'web.endpoint'
```

## MiddlewareResolver

```python
from logos_web.middleware import MiddlewareResolver

resolver = MiddlewareResolver(['a', 'b', 'c'])  # terminal default: 'web.endpoint'
resolver.first_middleware  # 'a'  (head, usado pelo dispatch)
resolver.next()  # 'b'
resolver.next()  # 'c'
resolver.next()  # 'web.endpoint'
resolver.next()  # 'web.endpoint' (lista vazia)
```

- O construtor separa o head (`first_middleware = middlewares[0]`) do resto
  (`middlewares[1:]`, copiado).
- `next()` faz `pop(0)` — ordem FIFO. É chamado apenas durante a instanciação
  dos middlewares `Singleton` (via `NextMiddlewareReference`), uma única vez.
- O resolver é `Singleton` no módulo: uma instância para toda a aplicação.

## NextMiddlewareReference

```python
from logos_web.reference import NextMiddlewareReference

# alias de Call('web.middleware_resolver', 'next', {})
NextMiddlewareReference()                  # resolver padrão: 'web.middleware_resolver'
NextMiddlewareReference('meu.resolver')    # resolver customizado
```

É resolvido **na instanciação do middleware** (parâmetro `nested`), retornando o
nome do próximo elo como string fixa. Por isso cada middleware `Singleton`
"aponta" para o próximo elo permanentemente, sem depender de estado mutável
por request.

## AbstractMiddleware (classe base)

```python
from logos_web.abstract import AbstractMiddleware

class MeuMiddleware(AbstractMiddleware):
    def __init__(self, nested: str):
        super().__init__(nested)   # guarda self.nested

    async def handle(self, context, request):
        # ... antes de delegar
        response = await super().handle(context, request)  # chama ctx.get(self.nested).handle(...)
        # ... depois de delegar (pode modificar response)
        return response
```

`AbstractMiddleware.handle` (em `abstract.py`):

```python
async def handle(self, context, request):
    return await context.get(self.nested).handle(context, request)
```

## Adicionar um middleware

1. Crie a classe (pode ser em `middleware.py` ou outro módulo):

```python
class HeaderMiddleware(AbstractMiddleware):
    async def handle(self, context, request):
        response = await super().handle(context, request)
        response.headers['X-Custom'] = 'valor'
        return response
```

2. Registre no container CDI como `Singleton` com `nested` apontando para o
   próximo elo via `NextMiddlewareReference`:

```python
from logos_web.reference import NextMiddlewareReference

'web.middleware.header': Singleton('meu_pacote.middleware.HeaderMiddleware', {
    'nested': NextMiddlewareReference()
})
```

3. Adicione o nome à lista de middlewares do módulo:

```python
LogosWebModule(middlewares=['web.middleware.logging', 'web.middleware.header'])
```

A ordem na lista define a ordem de execução: o primeiro da lista é o head
(executado primeiro). O último chama o terminal (`web.endpoint`).

## EndpointTerminal

```python
from logos_web.middleware import EndpointTerminal

terminal = EndpointTerminal(endpoint_ref)
response = await terminal.handle(context, request)
# -> endpoint_ref.get(context, 'handler') -> handler(request)
```

É o último elo da cadeia: resolve o endpoint real da rota e chama o handler.

## LoggingMiddleware (exemplo embutido)

```python
class LoggingMiddleware(AbstractMiddleware):
    async def handle(self, context, request):
        print(f'[logos-web] {request.method} {request.url.path}')
        return await super().handle(context, request)
```

Registrado como `web.middleware.logging` (Singleton) no módulo padrão.

## Testes

Veja `tests/test_middleware.py`:

- `test_no_middleware_returns_home_html` — sem middlewares, responde direto
- `test_logging_middleware_wraps_endpoint` — middleware de log imprime e delega
- `test_middleware_chain_order` — verifica FIFO do resolver (first_middleware + next())
- `test_two_middlewares_chain_in_order` — dois middlewares encadeados (log → header → endpoint)
- `test_middleware_resolver_is_per_request` — duas requests funcionam com a cadeia congelada do Singleton
