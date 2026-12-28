from typing import Any, Mapping
from markupsafe import Markup
from starlette.requests import Request
from logos_web.abstract import AbstractTemplating, AbstractSafeContextValue


class ContextTransformingTemplating(AbstractTemplating):

    def __init__(self, nested: AbstractTemplating, debug: bool = False):
        super().__init__()
        self.nested = nested
        self.debug = debug

    def _transform_value(self, value: Any, path: str = '') -> Any:
        if isinstance(value, dict):
            return {k: self._transform_value(v, f'{path}.{k}') for k, v in value.items()}
        if isinstance(value, list):
            return [self._transform_value(v, f'{path}[{i}]') for i, v in enumerate(value)]
        if not self._check_valid_value(value, path):
            raise ValueError(f'tipo não permitido em {path}: {type(value).__name__}')
        return value

    def _check_valid_value(self, value: Any, path: str) -> bool:
        return isinstance(value, (str, int, float, bool, type(None), Markup, AbstractSafeContextValue))


    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        if self.debug:
            context = self._transform_value(context, 'context')
        return await self.nested.render(path, context)


class RequestDataTemplating(AbstractTemplating):
    """Injeta o dict com os dados do request no context, antes das camadas aninhadas."""

    def __init__(self, nested: AbstractTemplating, request: Request = None):
        super().__init__()
        self.nested = nested
        self.request = request

    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        if self.request is None:
            return await self.nested.render(path, context)
        if 'request' in context:
            raise ValueError("render não aceita 'request' no context: reservado para dados do request")
        data = {
            'request': {
                'method': self.request.method,
                'path': self.request.url.path,
                'query_params': dict(self.request.query_params),
            }
        }
        return await self.nested.render(path, {**data, **context})
