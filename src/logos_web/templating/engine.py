from threading import Lock
from typing import Any, Mapping

from jinja2 import DictLoader, StrictUndefined, select_autoescape
from jinja2.sandbox import SandboxedEnvironment

from logos_web.abstract import AbstractTemplateLoader, AbstractTemplating, AbstractTemplateModule
from logos_web.templating.frozen import FrozenFunction, FrozenNamespace
from logos_web.templating.validation import validate_context


MAX_RANGE = 10_000


def safe_range(*args: int) -> range:
    """``range`` com teto de iterações: laço gigante de template falha cedo."""
    bounded = range(*args)
    if len(bounded) > MAX_RANGE:
        raise ValueError(f'range acima do limite de {MAX_RANGE} iterações')
    return bounded


class Jinja2Templating(AbstractTemplating):
    """Renderiza templates com sandbox, autoescape e globals ``modules`` congelados.

    Com ``debug=True`` valida o contexto em cada render (ver
    ``validate_context``); em produção a validação fica desligada para não
    pagar o custo por request.
    """

    def __init__(self, loader: AbstractTemplateLoader, modules: Mapping[str, AbstractTemplateModule] = None, debug: bool = False):
        super().__init__()
        self.loader = loader
        self.modules = modules or {}
        self.debug = debug
        self.env: SandboxedEnvironment | None = None
        self.lock = Lock()

    async def create_environment(self) -> SandboxedEnvironment:
        templates = await self.loader.load()
        env = SandboxedEnvironment(
            loader=DictLoader(templates),
            enable_async=True,
            autoescape=select_autoescape(default_for_string=True, default=True),
            undefined=StrictUndefined,
        )
        env.globals['modules'] = FrozenNamespace(self.make_globals())
        env.globals['range'] = safe_range
        for unsafe_filter in ('safe', 'xmlattr', 'urlize'):
            del env.filters[unsafe_filter]
        return env

    def make_globals(self) -> Mapping[str, Any]:
        return {
            name: FrozenNamespace({
                fn_name: FrozenFunction(fn, debug=self.debug)
                for fn_name, fn in module.define_functions().items()
            })
            for name, module in self.modules.items()
        }

    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        if 'modules' in context:
            raise ValueError("render não aceita 'modules' no context: use {{ modules.<modulo>.<funcao>() }} nos templates")
        if self.debug:
            validate_context(context)
        if self.env is None:
            with self.lock:
                if self.env is None:
                    self.env = await self.create_environment()
        return await self.env.get_template(path).render_async(context)
