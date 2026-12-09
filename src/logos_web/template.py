from pathlib import Path
from types import SimpleNamespace
from typing import Callable, Mapping, Any
from threading import Lock

from logos_web.abstract import AbstractTemplateLoader, AbstractTemplating, AbstractTemplateModule
from jinja2 import DictLoader, Environment


class DirectoryTemplateLoader(AbstractTemplateLoader):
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
        self.lock = Lock()

    async def load(self) -> Mapping[str, str]:
        if self.cache is None:
            with self.lock:
                if self.cache is None:
                    templates: dict[str, str] = {}
                    if not self.path.is_dir():
                        return templates
                    for file in sorted(self.path.rglob('*')):
                        if file.is_file():
                            relative = file.relative_to(self.path).as_posix()
                            templates[relative] = file.read_text(encoding='utf-8')
                    self.cache = templates
        return self.cache


class TemplateLoader(AbstractTemplateLoader):
    """Agrega os templates de todos os loaders registrados pelos módulos."""

    def __init__(self, loaders: Mapping[str, AbstractTemplateLoader]):
        super().__init__()
        self.loaders = loaders
        self.cache: dict[str, str] = {}

    async def load(self) -> Mapping[str, str]:
        if not self.cache:
            for module, loader in self.loaders.items():
                for template_path, template_content in (await loader.load()).items():
                    self.cache[f'@{module}:{template_path}'] = template_content
        return self.cache


class Jinja2Templating(AbstractTemplating):

    def __init__(self, loader: AbstractTemplateLoader, modules: Mapping[str, AbstractTemplateModule] = None):
        super().__init__()
        self.loader = loader
        self.modules = modules or {}
        self.env: Environment | None = None

    async def create_environment(self) -> Environment:
        templates = await self.loader.load()
        env = Environment(loader=DictLoader(templates), enable_async=True)
        env.globals.update(self.make_globals())
        return env

    def make_globals(self) -> Mapping[str, Any]:
        return {name: SimpleNamespace(**module.define_functions()) for name, module in self.modules.items()}

    async def render_template(self, path: str, context: Mapping[str, Any]) -> str:
        template = self.env.get_template(path)
        return await template.render_async(context)

    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        if self.env is None:
            self.env = await self.create_environment()
        return await self.render_template(path, context)
