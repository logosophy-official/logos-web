from typing import Callable, Mapping, Any
from starlette.applications import Starlette
from markupsafe import Markup
from logos_web.abstract import AbstractTemplateModule, AbstractTemplating
from urllib.parse import urlencode


class EmptyTemplateModule(AbstractTemplateModule):

    def define_functions(self) -> Mapping[str, Callable]:
        return {}


class WebTemplateModule(AbstractTemplateModule):

    def __init__(self, server: Starlette, templating: AbstractTemplating):
        super().__init__()
        self.server = server
        self.templating = templating

    def define_functions(self) -> Mapping[str, Callable]:
        return {
            'url_for': self.url_for,
            'render': self.render,
            'build_url_params': self.build_url_params
        }

    def url_for(self, name: str, **path_params) -> str:
        return self.server.url_path_for(name, **path_params)

    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        return Markup(await self.templating.render(path, context))

    def build_url_params(self, url: str, **kwargs) -> str:
        if '?' in url:
            raise ValueError(f'build_url_params não aceita url com query string: {url!r}')
        return '{url}?{params}'.format(
            url=url,
            params=urlencode({**kwargs})
        )