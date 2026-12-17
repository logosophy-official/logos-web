from typing import Any, Callable, Mapping
from markupsafe import Markup
from logos_web.abstract import AbstractTemplating


ContextTransformer = Callable[[Any], Any]

_SCALAR_TYPES = (str, int, float, bool, Markup)
_CONTAINER_TYPES = (list, tuple, set)


class ContextTransformingTemplating(AbstractTemplating):

    def __init__(self, nested: AbstractTemplating, transform: ContextTransformer = None, debug: bool = False):
        super().__init__()
        self.nested = nested
        self._transform = transform
        self.debug = debug

    async def _transform_value(self, value: Any, path: str = '') -> Any:
        if isinstance(value, dict):
            return {k: await self._transform_value(v, f'{path}.{k}') for k, v in value.items()}
        if isinstance(value, list):
            return [await self._transform_value(v, f'{path}[{i}]') for i, v in enumerate(value)]
        if not self._check_valid_value(value, path):
            raise ValueError(f'tipo não permitido em {path}: {type(value).__name__}')
        return value

    async def _check_valid_value(self, value: Any, path: str) -> bool:
        return isinstance(value, (str, int, float, bool, type(None), Markup))


    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        return await self.nested.render(path, await self._transform_value(context))
