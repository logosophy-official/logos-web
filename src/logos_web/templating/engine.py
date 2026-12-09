from threading import Lock
from typing import Any, Mapping

from jinja2 import DictLoader, select_autoescape
from jinja2.sandbox import SandboxedEnvironment
from markupsafe import Markup

from logos_web.abstract import AbstractTemplateLoader, AbstractTemplating, AbstractTemplateModule
from logos_web.templating.frozen import FrozenFunction, FrozenNamespace


def validate_context(context: Mapping[str, Any], path: str = 'context') -> None:
    """Valida recursivamente que o contexto contém só tipos básicos e ``Markup``.

    Templates só devem ver dado puro: escalares, dict/list/tuple/set aninhados
    e ``Markup`` (o caminho controlado para HTML). Qualquer objeto com API
    pública vira ``ValueError`` com o caminho completo — falha explícita e
    cedo, na cara de quem escreveu o controller.
    """
    if isinstance(context, (str, int, float, bool)) or context is None or isinstance(context, Markup):
        return
    if isinstance(context, dict):
        for key, value in context.items():
            if not isinstance(key, str):
                raise ValueError(f'chave não-string no context em {path}: {key!r}')
            validate_context(value, f'{path}.{key}')
        return
    if isinstance(context, (list, tuple, set)):
        for index, value in enumerate(context):
            validate_context(value, f'{path}[{index}]')
        return
    raise ValueError(f'tipo não permitido no context em {path}: {type(context).__name__}')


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
        if self.debug:
            validate_context(context)
        if self.env is None:
            with self.lock:
                if self.env is None:
                    self.env = await self.create_environment()
        return await self.env.get_template(path).render_async(context)
