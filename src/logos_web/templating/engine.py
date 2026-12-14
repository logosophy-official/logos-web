from threading import Lock
from typing import Any, Mapping

from jinja2 import DictLoader, Environment, StrictUndefined, select_autoescape
from jinja2.sandbox import SandboxedEnvironment

from logos_cdi.abstract import AbstractContext
from logos_web.abstract import (
    AbstractTemplateEnvironment,
    AbstractTemplateLoader,
    AbstractTemplating,
)
from logos_web.templating.mixin import TemplateModuleMixin
from logos_web.templating.validation import validate_context


MAX_RANGE = 10_000

RESERVED_GLOBALS = frozenset({'range'})


def safe_range(*args: int) -> range:
    """``range`` com teto de iterações: laço gigante de template falha cedo."""
    bounded = range(*args)
    if len(bounded) > MAX_RANGE:
        raise ValueError(f'range acima do limite de {MAX_RANGE} iterações')
    return bounded


class SandboxedTemplateEnvironment(AbstractTemplateEnvironment):
    """Serviço Singleton: cria e cacheia o ``SandboxedEnvironment`` base.

    O env guarda o cache de compilação dos templates. Globals base
    (``range`` seguro, sem filtros unsafe) são configurados aqui.
    """

    def __init__(self, loader: AbstractTemplateLoader):
        super().__init__()
        self.loader = loader
        self.env: SandboxedEnvironment | None = None
        self.lock = Lock()
        self.base_globals: dict[str, Any] = {}

    async def get_env(self) -> SandboxedEnvironment:
        if self.env is None:
            with self.lock:
                if self.env is None:
                    templates = await self.loader.load()
                    env = SandboxedEnvironment(
                        loader=DictLoader(templates),
                        enable_async=True,
                        autoescape=select_autoescape(default_for_string=True, default=True),
                        undefined=StrictUndefined,
                    )
                    env.globals['range'] = safe_range
                    for unsafe_filter in ('safe', 'xmlattr', 'urlize'):
                        del env.filters[unsafe_filter]
                    self.base_globals = dict(env.globals)
                    self.env = env
        return self.env


class RequestTemplateEnvironment(TemplateModuleMixin, AbstractTemplateEnvironment):
    """Decorador por request: injeta os módulos do grupo CDI nos globals.

    Recebe o env base (cacheado) e o mapping de módulos (``Group`` do CDI,
    resolvido no contexto do request). A cada ``get_env``, faz ``update``
    nos globals — mutando o dict existente porque os templates cacheados
    seguram a referência a ele.
    """

    def __init__(self, nested: AbstractTemplateEnvironment, modules: Mapping[str, AbstractTemplateModule], debug: bool = False):
        super().__init__()
        self.nested = nested
        self.modules = modules
        self.debug = debug

    async def get_env(self) -> Environment:
        env = await self.nested.get_env()
        env.globals.update(self.make_globals(self.modules, debug=self.debug))
        return env


class Jinja2Templating(AbstractTemplating):
    """Renderiza templates usando o ``AbstractTemplateEnvironment``.

    Não sabe de CDI: recebe o env já com os globals do request e renderiza.
    O ``cdi_context`` é repassado pro env service. Com ``debug=True``
    valida o contexto em cada render.
    """

    def __init__(self, env: AbstractTemplateEnvironment, debug: bool = False):
        super().__init__()
        self.env_service = env
        self.debug = debug

    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        env = await self.env_service.get_env()
        reserved = RESERVED_GLOBALS | {k for k in env.globals if k not in RESERVED_GLOBALS}
        for name in reserved:
            if name in context:
                raise ValueError(f"render não aceita '{name}' no context: '{name}' é reservado para template global")
        if self.debug:
            validate_context(context)
        return await env.get_template(path).render_async(context)
