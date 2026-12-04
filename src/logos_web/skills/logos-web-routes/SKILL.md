---
name: logos-web-routes
description: Load when adding or modifying routes in logos-web — YAML route files, YamlRouteRegister, RouterRegister chaining via parent, endpoint parsing (Method vs Reference), and url_path_for naming.
---

# logos-web: rotas via YAML

Rotas são declaradas em arquivos YAML e registradas no Starlette via
`YamlRouteRegister` (em `src/logos_web/register.py`).

## Formato do arquivo

```yaml
routes:
  home:                              # name da rota -> server.url_path_for('home')
    path: /
    methods: [GET]                   # opcional, default: [GET]
    endpoint: web.controller.home:index
  health:
    path: /health
    methods: [GET, POST]
    endpoint: web.controller.home:index
```

- A chave de cada entrada em `routes:` vira o `name` passado ao Starlette.
- `path` e `endpoint` são obrigatórios; `methods` é opcional (default `['GET']`).

## Parsing do endpoint

O campo `endpoint` aceita dois formatos:

| Formato | Resolve para | Exemplo |
|---|---|---|
| `recurso:método` | `Method(resource, method)` | `web.controller.home:index` |
| `recurso` | `Reference(resource)` | `web.controller.home` |

O split é no primeiro `:` (`split(':', 1)`), então nomes de recurso com `:` não são suportados.

## YamlRouteRegister

```python
from logos_web.register import YamlRouteRegister

register = YamlRouteRegister('caminho/routes.yml', parent=outro_register)
router = register.define_routes(router)
```

- Lê o arquivo com `yaml.safe_load` + `Path.read_text(encoding='utf-8')`.
- Arquivo vazio ou sem chave `routes:` é tratado como lista vazia (não levanta erro).
- Cada rota chama `router.add_route(path, methods, endpoint_ref, name=name)`.

## Encadeamento via parent (Chain of Responsibility)

`YamlRouteRegister` e `RouterRegister` aceitam um `parent: AbstractRouteRegister`.
O parent é chamado **antes** de registrar as rotas do próprio registro:

```
YamlRouteRegister.define_routes(router)
  -> parent.define_routes(router)     # primeiro o parent
  -> registra rotas do YAML            # depois as próprias
  -> retorna router
```

No módulo padrão, o parent é `Decorated(context)` — permite que módulos
posteriores (com prioridade maior no CDI) sobrescrevam ou estendam o registro:

```python
'web.router_register': Service('logos_web.register.YamlRouteRegister', {
    'path': str(self.dirname / 'routes.yml'),
    'parent': Decorated(context),
})
```

Para adicionar rotas de outro arquivo YAML, registre outro `YamlRouteRegister`
com `parent` apontando para o `web.router_register` existente.

## RouterRegister (base no-op)

```python
from logos_web.register import RouterRegister

register = RouterRegister(parent=...)  # só delega ao parent, não adiciona rotas
```

Útil como nó base de uma cadeia de registros ou para testes.

## Adicionar uma nova rota

1. Crie o método no controller (`src/logos_web/controller.py`):

```python
class MeuController:
    async def minha_acao(self, request: Request) -> Response:
        return Response('ok')
```

2. Registre o controller no módulo (`src/logos_web/__init__.py`):

```python
'web.controller.meu': Service('logos_web.controller.MeuController', {})
```

3. Adicione a rota no `routes.yml`:

```yaml
routes:
  minha-rota:
    path: /minha-rota
    methods: [GET, POST]
    endpoint: web.controller.meu:minha_acao
```

## Testes

Veja `tests/test_routes.py`:

- `test_yaml_route_register_loads_routes` — YAML completo com 2 rotas, testado via `TestClient`
- `test_yaml_endpoint_without_method_uses_reference` — parsing de `Reference` vs `Method`
- `test_yaml_empty_file` — arquivo vazio não levanta exceção
- `test_yaml_route_name` — `server.url_path_for('home')` funciona
- `test_default_module_routes_yml` — o `routes.yml` empacotado responde em `/`
