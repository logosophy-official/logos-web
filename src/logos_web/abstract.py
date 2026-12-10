from abc import ABC, abstractmethod
from typing import Callable, Mapping

from starlette.routing import Router
from starlette.responses import Response, HTMLResponse
from starlette.requests import Request
from typing import Iterable, Literal, Optional, Self, Mapping, Any
from logos_cdi.abstract import AbstractReference, AbstractContext


class AbstractRouter(ABC):

    @abstractmethod
    def add_route(self, path: str, methods: Iterable[Literal['GET', 'POST', 'PUT', 'DELETE']], endpoint: AbstractReference, name: Optional[str] = None) -> Self: ...


class AbstractRouteRegister(ABC):

    @abstractmethod
    def define_routes(self, router: AbstractRouter) -> AbstractRouter:  ...


class AbstractMiddleware(ABC):

    def __init__(self, nested: str):
        self.nested = nested

    async def handle(self, context: AbstractContext, request: Request) -> Response:
        return await context.get(self.nested).handle(context, request)


class AbstractEndpoint(ABC):
    """Terminal da cadeia de middlewares: consome o endpoint real da rota."""

    @abstractmethod
    async def handle(self, context: AbstractContext, request: Request) -> Response: ...


class AbstractTemplateModule(ABC):
    """Módulo de funções de template: expõe um objeto global no Jinja2.

    Cada implementação é registrada como ``web.template_module:<nome>``;
    o ``define_functions`` lista explicitamente o que vira global, então
    ``{{ <nome>.<função>() }}`` fica disponível nos templates.
    """

    @abstractmethod
    def define_functions(self) -> Mapping[str, Callable]: ...


class AbstractEventSubscriber(ABC):
    """Subscriber de eventos: declara quais eventos escuta e com qual handler.

    Cada implementação é registrada como ``web.event_subscriber:<nome>``; o
    ``define_listeners`` retorna o mapping ``evento -> handler`` (handlers
    ``async`` recebendo um ``Event``), no mesmo espírito do
    ``AbstractTemplateModule.define_functions``. Cada evento aceita um único
    handler — duplicidade entre subscribers é erro no boot.
    """

    @abstractmethod
    def define_listeners(self) -> Mapping[str, Callable]: ...


class AbstractTemplateLoader(ABC):

    @abstractmethod
    async def load(self) -> Mapping[str, str]: ...


class AbstractTemplating(ABC):

    @abstractmethod
    async def render(self, path: str, context: Mapping[str, Any]) -> str: ...

    async def render_response(self, path: str, context: Mapping[str, Any], status_code: int = 200, headers: Optional[Mapping[str, str]] = None) -> Response:
        html = await self.render(path, context)
        return HTMLResponse(html, status_code=status_code, headers=dict(headers) if headers else None)