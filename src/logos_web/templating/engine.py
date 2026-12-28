from collections import OrderedDict
from typing import Any, Mapping

from jinja2 import DictLoader, Environment, StrictUndefined, select_autoescape
from jinja2.sandbox import SandboxedEnvironment

from logos_web.abstract import AbstractTemplateLoader, AbstractTemplateModule, AbstractTemplating
from logos_web.templating.mixin import TemplateModuleMixin


MAX_RANGE = 10_000
MAX_OVERLAYS = 128


def safe_range(*args: int) -> range:
    bounded = range(*args)
    if len(bounded) > MAX_RANGE:
        raise ValueError(f'range acima do limite de {MAX_RANGE} iterações')
    return bounded


class SandboxedTemplateEnvironment:
    """Env base da aplicação: sandbox + templates do loader.

    Não carrega globals de módulos: eles variam por request e são injetados
    a cada render pelo Jinja2Templating. Oferece overlays com templates
    extras, cacheados por key (LRU de MAX_OVERLAYS).
    """

    def __init__(self, loader: AbstractTemplateLoader):
        self.loader = loader
        self.env: SandboxedEnvironment | None = None
        self._overlays: OrderedDict[Any, Environment] = OrderedDict()

    async def get_env(self) -> SandboxedEnvironment:
        if self.env is None:
            env = SandboxedEnvironment(
                loader=DictLoader(await self.loader.load()),
                enable_async=True,
                autoescape=select_autoescape(default_for_string=True, default=True),
                undefined=StrictUndefined,
            )
            env.globals['range'] = safe_range
            for unsafe_filter in ('safe', 'xmlattr', 'urlize'):
                del env.filters[unsafe_filter]
            self.env = env
        return self.env

    def derive_env(self, key: Any, templates: Mapping[str, str]) -> Environment:
        env = self._overlays.get(key)
        if env is None:
            env = self.env.overlay(loader=DictLoader(dict(templates)))
            self._overlays[key] = env
            if len(self._overlays) > MAX_OVERLAYS:
                self._overlays.popitem(last=False)
        else:
            self._overlays.move_to_end(key)
        return env


class Jinja2Templating(TemplateModuleMixin, AbstractTemplating):
    """Renderiza com o env base ou, havendo loaders extras, com um overlay
    derivado deles (mesmo conjunto de loaders → mesmo overlay)."""

    def __init__(
        self,
        base: SandboxedTemplateEnvironment,
        modules: Mapping[str, AbstractTemplateModule] = None,
        loaders: Mapping[str, AbstractTemplateLoader] = None,
    ):
        super().__init__()
        self.base = base
        self.modules = modules or {}
        self.loaders = loaders or {}

    def get_globals(self) -> Mapping[str, Any]:
        return self.make_globals(self.modules)

    async def get_env(self) -> Environment:
        await self.base.get_env()
        if not self.loaders:
            return self.base.env
        templates = dict(await self.base.loader.load())
        for name, loader in self.loaders.items():
            for path, content in (await loader.load()).items():
                templates[f'@{name}:{path}'] = content
        return self.base.derive_env(tuple(sorted(self.loaders.items())), templates)

    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        env = await self.get_env()
        template_globals = self.get_globals()
        reserved = (env.globals.keys() | template_globals.keys()) & context.keys()
        if reserved:
            name = min(reserved)
            raise ValueError(f"render não aceita '{name}' no context: '{name}' é reservado para template global")
        return await env.get_template(path).render_async({**template_globals, **context})
