from logos_cdi.application import Application
from logos_cli import CLIModule
from logos_web import WebModule
from logos_web.abstract import AbstractSafeContextValue
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s: %(message)s',
)


from logos_web.reference import OptionalReference
from logos_web.abstract import AbstractTemplating
from logos_cdi.application import AbstractModule
from logos_cdi.references import Reference, Decorated
from logos_cdi.builder import ContextBuilder
from typing import Any, Optional, Iterable

class ProxyAcessor(AbstractSafeContextValue):

    def __init__(self, target: Any, logs: set, prefix: Optional[str] = None, exclude: Optional[Iterable[str]] = None):
        self._target = target
        self._logs = logs
        self._prefix = prefix
        self._exclude = exclude or []

    def __getattr__(self, name):
        exclude = []
        value = getattr(self._target, name)
        path = name if not self._prefix else f'{self._prefix}.{name}'
        if not isinstance(value, (list, dict)) and name not in self._exclude:
            self._logs.add(path)
            return value
        if isinstance(value, dict):
            exclude = ['items', 'keys', 'values']
        return ProxyAcessor(value, self._logs, path, exclude)

    def __getitem__(self, key):
        exclude = []
        value = self._target[key]
        if isinstance(key, int):
            key = '*'
        path = key if not self._prefix else f'{self._prefix}.{key}'
        if not isinstance(value, (list, dict)) and key not in self._exclude:
            self._logs.add(path)
            return value
        if isinstance(value, dict):
            exclude = ['items', 'keys', 'values']
        return ProxyAcessor(value, self._logs, path, exclude)

    def __contains__(self, item):
        return item in self._target

    def __len__(self):
        return len(self._target)

    def __bool__(self):
        return bool(self._target)

    def __repr__(self):
        return repr(self._target)


class ApplyProxyContextTemplating(AbstractTemplating):

    def __init__(self, decorated: AbstractTemplating):
        self.decorated = decorated

    async def render(self, path, context):
        properties = set()
        try:
            return await self.decorated.render(path, ProxyAcessor(context, properties, 'context'))
        finally:
            logging.debug('contexto acessado no render %s: %s', path, sorted(properties))


class SampleModule(AbstractModule):

    def define_context(self, context):
        return ContextBuilder(context)\
            .add_service('web.templating.proxy', 'main.ApplyProxyContextTemplating', {
                'decorated': Reference('web.templating.decorated')
            })\
            .add_service('web.templating', 'logos_web.templating.decorator.RequestDataTemplating', {
                'nested': Reference('web.templating.proxy'),
                'request': OptionalReference('web.request')
            })\
            .build()


app = Application(
    modules=[
        CLIModule(),
        WebModule(
            middlewares=[
                "web.middleware.exception",
                "web.middleware.logging",
            ]
        ),
        SampleModule()
    ]
)
