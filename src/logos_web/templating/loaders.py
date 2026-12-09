import asyncio

from pathlib import Path
from typing import Mapping

from logos_web.abstract import AbstractTemplateLoader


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

    async def load(self) -> Mapping[str, str]:
        if self.cache is None:
            self.cache = await asyncio.to_thread(self._load_sync)
        return self.cache


class TemplateLoader(AbstractTemplateLoader):
    """Agrega os templates de todos os loaders registrados pelos módulos.

    Carrega os loaders em paralelo (``asyncio.gather``) e expõe cada módulo
    sob o prefixo ``@<modulo>:``.
    """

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
