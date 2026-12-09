import asyncio
from pathlib import Path
from typing import Mapping, Any
from logos_web.abstract import AbstractTemplateLoader, AbstractTemplating
from jinja2 import DictLoader
from jinja2.sandbox import SandboxedEnvironment as Environment


class DirectoryTemplateLoader(AbstractTemplateLoader):

    def __init__(self, path: str | Path):
        super().__init__()
        self.path = Path(path) if isinstance(path, str) else path
        self.cache: Mapping[str, str] | None = None
        self.lock = asyncio.Lock()

    def _load_sync(self) -> dict[str, str]:
        templates: dict[str, str] = {}
        if not self.path.is_dir():
            return templates
        for file in sorted(self.path.rglob('*')):
            if file.is_file():
                relative = file.relative_to(self.path).as_posix()
                templates[relative] = file.read_text(encoding='utf-8')
        return templates

    async def load(self) -> Mapping[str, str]:
        if self.cache is None:
            async with self.lock:
                if self.cache is None:
                    self.cache = await asyncio.to_thread(self._load_sync)
        return self.cache


class TemplateLoader(AbstractTemplateLoader):
    """Agrega os templates de todos os loaders registrados pelos módulos."""

    def __init__(self, loaders: Mapping[str, AbstractTemplateLoader]):
        super().__init__()
        self.loaders = loaders
        self.cache: dict[str, str] = {}
        self.lock = asyncio.Lock()

    async def load(self) -> Mapping[str, str]:
        if not self.cache:
            async with self.lock:
                if not self.cache:
                    results = await asyncio.gather(
                        *(loader.load() for loader in self.loaders.values())
                    )
                    for module, templates in zip(self.loaders.keys(), results):
                        for template_path, template_content in templates.items():
                            self.cache[f'@{module}:{template_path}'] = template_content
        return self.cache


class Jinja2Templating(AbstractTemplating):

    def __init__(self, loader: AbstractTemplateLoader, max_concurrency: int = 8, debug: bool = False):
        super().__init__()
        self.loader = loader
        self.env: Environment | None = None
        self.lock = asyncio.Lock()
        self.semaphore = asyncio.Semaphore(max_concurrency)
        self.compiled: set[str] = set()
        self.debug = debug

    async def _compile(self, name: str) -> None:
        async with self.semaphore:
            await asyncio.to_thread(self.env.get_template, name)
        self.compiled.add(name)

    async def startup(self) -> None:
        async with self.lock:
            if self.env is None:
                templates = await self.loader.load()
                self.env = Environment(
                    loader=DictLoader(templates),
                    auto_reload=False,
                )
                # Pré-compila todos os templates em paralelo, limitado pelo semáforo
                await asyncio.gather(*(self._compile(name) for name in templates))

    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        if self.env is None:
            await self.startup()
        assert self.env is not None

        if path not in self.compiled:
            template = await asyncio.to_thread(self.env.get_template, path)
            self.compiled.add(path)
        else:
            template = self.env.get_template(path)
        try:
            return template.render(context)
        finally:
            if self.debug:
                self.env = None
                self.compiled.clear()
