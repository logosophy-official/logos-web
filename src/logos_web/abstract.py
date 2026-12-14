from abc import ABC, abstractmethod
from starlette.routing import Router
from starlette.responses import Response, HTMLResponse
from starlette.requests import Request
from typing import Callable, Iterable, Literal, Optional, Self, Mapping, Any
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


class AbstractTemplateLoader(ABC):

    @abstractmethod
    async def load(self) -> Mapping[str, str]: ...


class AbstractTemplateEnvironment(ABC):
    """Prove o ``Environment`` Jinja2 para render, possivelmente por request."""

    @abstractmethod
    async def get_env(self) -> Any: ...


class AbstractTemplating(ABC):

    @abstractmethod
    async def render(self, path: str, context: Mapping[str, Any]) -> str: ...

    async def render_response(self, path: str, context: Mapping[str, Any], status_code: int = 200, headers: Optional[Mapping[str, str]] = None) -> Response:
        html = await self.render(path, context)
        return HTMLResponse(html, status_code=status_code, headers=dict(headers) if headers else None)