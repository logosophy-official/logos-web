from pathlib import Path
from typing import Optional

from logos_cdi.references import Method, Reference, AbstractReference
from logos_web.abstract import AbstractRouteRegister, AbstractRouter


class RouterRegister(AbstractRouteRegister):

    def __init__(self, parent: Optional[AbstractRouteRegister] = None):
        self._parent = parent

    def define_routes(self, router: AbstractRouter) -> AbstractRouter:
        if self._parent is not None:
            router = self._parent.define_routes(router)
        return router


class YamlRouteRegister(AbstractRouteRegister):

    def __init__(self, path: str | Path, parent: Optional[AbstractRouteRegister] = None):
        self.path = Path(path) if isinstance(path, str) else path
        self._parent = parent

    def _parse_endpoint(self, value: str) -> AbstractReference:
        if ':' in value:
            resource, method = value.split(':', 1)
            return Method(resource, method)
        return Reference(value)

    def define_routes(self, router: AbstractRouter) -> AbstractRouter:
        import yaml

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
