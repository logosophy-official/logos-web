from datetime import datetime
from typing import Callable, Mapping

from logos_web.abstract import AbstractTemplateModule


class WebTemplateModule(AbstractTemplateModule):
    """Funções de template do próprio logos-web, expostas como ``{{ modules.web.* }}``."""

    def define_functions(self) -> Mapping[str, Callable]:
        return {
            'year': self.year,
        }

    def year(self) -> int:
        return datetime.now().year
