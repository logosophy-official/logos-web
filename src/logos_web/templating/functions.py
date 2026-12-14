from typing import Callable, Mapping, Any
from starlette.applications import Starlette
from starlette.requests import Request
from markupsafe import Markup
from logos_web.abstract import AbstractTemplateModule, AbstractTemplating
from urllib.parse import urlencode


class EmptyTemplateModule(AbstractTemplateModule):
    """Módulo de template vazio: nenhuma função global exposta."""

    def define_functions(self) -> Mapping[str, Callable]:
        return {}


class WebTemplateModule(AbstractTemplateModule):
    """Funções de template do próprio logos-web, expostas como ``{{ web.* }}``."""

    def __init__(self, server: Starlette, templating: AbstractTemplating, request: Request):
        super().__init__()
        self.server = server
        self.templating = templating
        self.request = request

    def define_functions(self) -> Mapping[str, Callable]:
        return {
            'url_for': self.url_for,
            'render': self.render,
            'get_url_param': self.get_url_param,
            'build_url_params': self.build_url_params
        }

    def url_for(self, name: str, **path_params) -> str:
        return self.server.url_path_for(name, **path_params)

    def render(self, path: str, context: Mapping[str, Any]) -> str:
        return Markup(self.templating.render(path, context))

    def get_url_param(self, key: str, _default: Any) -> Any:
        return self.request.query_params.get(key, _default)

    def build_url_params(self, __base__: Mapping[str, Any], **kwargs) -> Mapping[str, Any]:
        return urlencode({**__base__, **kwargs})

