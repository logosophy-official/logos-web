from pathlib import Path
from typing import Optional

import yaml

from logos_cdi.references import Method, Reference, AbstractReference
from logos_web.abstract import AbstractRouteRegister, AbstractRouter


class RouterRegister(AbstractRouteRegister):
    """Registra rotas no router, delegando primeiro ao parent (se houver).

    Ordem de execução: parent.define_routes() → rotas deste registro.
    Use ``parent`` para encadear múltiplos módulos via CDI.
    """

    def __init__(self, parent: Optional[AbstractRouteRegister] = None):
        self._parent = parent

    def define_routes(self, router: AbstractRouter) -> AbstractRouter:
        if self._parent is not None:
            router = self._parent.define_routes(router)
        return router


class YamlRouteRegister(AbstractRouteRegister):
    """Carrega rotas de um arquivo YAML e registra no router.

    Formato do arquivo — a chave de cada rota é o ``name``::

        routes:
          home:
            path: /
            methods: [GET]
            endpoint: web.controller.home:index

    O campo ``endpoint`` aceita ``recurso:método`` (vira ``Method``) ou só
    ``recurso`` (vira ``Reference``). O ``parent`` é chamado depois, permitindo
    que rotas deste arquivo tenham prioridade sobre o coringa do parent.
    """

    def __init__(self, path: str | Path, parent: Optional[AbstractRouteRegister] = None):
        self.path = Path(path) if isinstance(path, str) else path
        self._parent = parent

    def _parse_endpoint(self, value: str) -> AbstractReference:
        if ':' in value:
            resource, method = value.split(':', 1)
            return Method(resource, method)
        return Reference(value)

    def define_routes(self, router: AbstractRouter) -> AbstractRouter:
        data = yaml.safe_load(self.path.read_text(encoding='utf-8')) or {}
        for name, route in (data.get('routes') or {}).items():
            router = router.add_route(
                route['path'],
                list(route.get('methods', ['GET'])),
                self._parse_endpoint(route['endpoint']),
                name=name,
            )

        if self._parent is not None:
            router = self._parent.define_routes(router)
        return router
