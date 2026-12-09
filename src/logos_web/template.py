import asyncio
from pathlib import Path
from typing import Callable, Mapping, Any
from threading import Lock

from logos_web.abstract import AbstractTemplateLoader, AbstractTemplating, AbstractTemplateModule
from jinja2 import DictLoader, select_autoescape
from jinja2.sandbox import SandboxedEnvironment


class DirectoryTemplateLoader(AbstractTemplateLoader):
    """Carrega todos os templates do diretório ``templates/`` dentro do módulo.

    Cada módulo registra este loader apontando para o seu próprio ``dirname``;
    os templates ficam disponíveis no Jinja2 como ``@<modulo>:<caminho_relativo>``.
    A leitura de arquivos roda em thread (``asyncio.to_thread``) para não
    bloquear o event loop.
    """

    def __init__(self, path: str | Path):
        super().__init__()
        self.path = Path(path) if isinstance(path, str) else path
        self.cache = None

    def _load_sync(self) -> dict[str, str]:
        templates: dict[str, str] = {}
        if not self.path.is_dir():
            return templates
        for file in sorted(self.path.rglob('*')):
            if file.is_file():
                relative = file.relative_to(self.path).as_posix()
                templates[relative] = file.read_text(encoding='utf-8')
        return templates
    """Carrega todos os templates do diretório ``templates/`` dentro do módulo.

    Cada módulo registra este loader apontando para o seu próprio ``dirname``::

        'web.template_loader:meu_modulo': Service('logos_web.template.DirectoryTemplateLoader', {
            'dirname': str(self.dirname),
        })

    Os templates ficam disponíveis no Jinja2 como ``@meu_modulo:<caminho_relativo>``.
    """

    def __init__(self, path: str | Path):
        super().__init__()
        self.path = Path(path) if isinstance(path, str) else path
        self.cache = None

    async def load(self) -> Mapping[str, str]:
        if self.cache is None:
            self.cache = await asyncio.to_thread(self._load_sync)
        return self.cache


class TemplateLoader(AbstractTemplateLoader):
    """Agrega os templates de todos os loaders registrados pelos módulos."""

    def __init__(self, loaders: Mapping[str, AbstractTemplateLoader]):
        super().__init__()
        self.loaders = loaders
        self.cache: dict[str, str] = {}

    async def load(self) -> Mapping[str, str]:
        if not self.cache:
            results = await asyncio.gather(*(loader.load() for loader in self.loaders.values()))
            for module, templates in zip(self.loaders.keys(), results):
                for template_path, template_content in templates.items():
                    self.cache[f'@{module}:{template_path}'] = template_content
        return self.cache


class FrozenNamespace:
    """Namespace somente leitura: acesso direto por atributo, sem escrita.

    O ``__getattr__`` resolve o nome no mapeamento interno, então o Jinja2
    acerta na primeira tentativa (sem cair no fallback de subscript do
    ``Environment.getattr``); o ``__setattr__`` bloqueia qualquer atribuição.
    """

    __slots__ = ('_mapping',)

    def __init__(self, mapping: Mapping[str, Any]):
        object.__setattr__(self, '_mapping', mapping)

    def __getattribute__(self, name: str) -> Any:
        if name.startswith('_') and name != '__class__':
            raise AttributeError('globals de template são somente leitura')
        return object.__getattribute__(self, name)

    def __getattr__(self, name: str) -> Any:
        try:
            return object.__getattribute__(self, '_mapping')[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError('globals de template são somente leitura')

    def __delattr__(self, name: str) -> None:
        raise AttributeError('globals de template são somente leitura')


class FrozenFunction:
    """Callable somente leitura: delega a chamada e bloqueia o resto.

    Impede que o template anexe atributos na função real ou alcance
    internos como ``__globals__``; apenas ``__call__`` vaza.
    """

    __slots__ = ('_func',)

    def __init__(self, func: Callable):
        object.__setattr__(self, '_func', func)

    def __getattribute__(self, name: str) -> Any:
        if name.startswith('_') and name != '__class__':
            raise AttributeError('funções de template são somente leitura')
        return object.__getattribute__(self, name)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return object.__getattribute__(self, '_func')(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        raise AttributeError('funções de template são somente leitura')

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError('funções de template são somente leitura')

    def __delattr__(self, name: str) -> None:
        raise AttributeError('funções de template são somente leitura')


class Jinja2Templating(AbstractTemplating):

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
            raise ValueError("render n\u00e3o aceita 'modules' no context: use {{ modules.<modulo>.<funcao>() }} nos templates")
        if self.env is None:
            with self.lock:
                if self.env is None:
                    self.env = await self.create_environment()
        return await self.env.get_template(path).render_async(context)
