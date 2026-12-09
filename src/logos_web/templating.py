from datetime import datetime
from threading import Lock
from typing import Any, Callable, Mapping

from jinja2 import DictLoader, select_autoescape
from jinja2.sandbox import SandboxedEnvironment

from logos_web.abstract import AbstractTemplateLoader, AbstractTemplating, AbstractTemplateModule
from logos_web.frozen import FrozenFunction, FrozenNamespace


class WebTemplateModule(AbstractTemplateModule):
    """Funções de template do próprio logos-web, expostas como ``{{ modules.web.* }}``."""

    def define_functions(self) -> Mapping[str, Callable]:
        return {
            'year': self.year,
        }

    def year(self) -> int:
        return datetime.now().year


class Jinja2Templating(AbstractTemplating):
    """Renderiza templates com sandbox, autoescape e globals ``modules`` congelados."""

    def __init__(self, loader: AbstractTemplateLoader, modules: Mapping[str, AbstractTemplateModule] = None):
        super().__init__()
        self.loader = loader
        self.modules = modules or {}
        self.env: SandboxedEnvironment | None = None
        self.lock = Lock()

    async def create_environment(self) -> SandboxedEnvironment:
        templates = await self.loader.load()
        env = SandboxedEnvironment(
            loader=DictLoader(templates),
            enable_async=True,
            autoescape=select_autoescape(default_for_string=True, default=True),
        )
        env.globals['modules'] = FrozenNamespace(self.make_globals())
        return env

    def make_globals(self) -> Mapping[str, Any]:
        return {
            name: FrozenNamespace({fn_name: FrozenFunction(fn) for fn_name, fn in module.define_functions().items()})
            for name, module in self.modules.items()
        }

    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        if 'modules' in context:
            raise ValueError("render não aceita 'modules' no context: use {{ modules.<modulo>.<funcao>() }} nos templates")
        if self.env is None:
            with self.lock:
                if self.env is None:
                    self.env = await self.create_environment()
        return await self.env.get_template(path).render_async(context)
