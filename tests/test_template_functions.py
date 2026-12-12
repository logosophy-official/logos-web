import asyncio
from datetime import datetime
from typing import Any, Callable, Mapping

from logos_web.abstract import AbstractTemplateModule
from logos_web.template import Jinja2Templating, TemplateLoader, WebTemplateModule


class StubTemplateModule(AbstractTemplateModule):

    def define_functions(self) -> Mapping[str, Callable]:
        return {'greet': self.greet}

    def greet(self, name: str) -> str:
        return f'ola {name}'


class StubLoader(TemplateLoader):

    def __init__(self, templates: dict[str, str]):
        super().__init__(loaders={})
        self.cache = templates

    async def load(self) -> Mapping[str, str]:
        return self.cache


def make_templating() -> Jinja2Templating:
    return Jinja2Templating(
        loader=StubLoader({
            'ola.html': '{{ modules.stub.greet("mundo") }}',
            'ano.html': 'ano {{ modules.web.year() }}',
        }),
        modules={'stub': StubTemplateModule(), 'web': WebTemplateModule()},
    )


def test_module_functions_exposed_as_template_globals():
    html = asyncio.run(make_templating().render('ola.html', {}))
    assert html == 'ola mundo'


def test_builtin_web_module_year():
    html = asyncio.run(make_templating().render('ano.html', {}))
    assert html == f'ano {datetime.now().year}'
