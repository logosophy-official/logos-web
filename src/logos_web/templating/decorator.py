from typing import Any, Callable, Mapping
from markupsafe import Markup
from logos_web.abstract import AbstractTemplating


ContextTransformer = Callable[[Any], Any]

_SCALAR_TYPES = (str, int, float, bool, Markup)
_CONTAINER_TYPES = (list, tuple, set)


class ContextTransformingTemplating(AbstractTemplating):

    def __init__(self, nested: AbstractTemplating, transform: ContextTransformer = None, validate: bool = True):
        super().__init__()
        self.nested = nested
        self._transform = transform
        self.validate = validate

    def transform(self, value: Any, path: str = 'value') -> Any:
        if self._transform is not None:
            result = self._transform(value)
            if self.validate:
                self._validate_value(result, path)
            return result

        t = type(value)
        if t in _SCALAR_TYPES or value is None:
            return value
        if t is dict:
            out = {}
            for k, v in value.items():
                if not isinstance(k, str):
                    raise ValueError(f'chave não-string em {path}: {k!r}')
                out[k] = self.transform(v, f'{path}.{k}')
            return out
        if t in _CONTAINER_TYPES:
            return [self.transform(v, f'{path}[{i}]') for i, v in enumerate(value)]
        d = getattr(value, '__dict__', None)
        if d is not None:
            return {k: self.transform(v, f'{path}.{k}') for k, v in d.items() if not k.startswith('_')}
        result = str(value)
        if self.validate:
            self._validate_value(result, path)
        return result

    def _validate_value(self, value: Any, path: str) -> None:
        t = type(value)
        if t in _SCALAR_TYPES or value is None:
            return
        if t is dict:
            for k, v in value.items():
                if not isinstance(k, str):
                    raise ValueError(f'chave não-string em {path}: {k!r}')
                self._validate_value(v, f'{path}.{k}')
            return
        if t in _CONTAINER_TYPES:
            for i, v in enumerate(value):
                self._validate_value(v, f'{path}[{i}]')
            return
        raise ValueError(f'tipo não permitido em {path}: {t.__name__}')

    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        transformed = {key: self.transform(value, f'context.{key}') for key, value in context.items()}
        return await self.nested.render(path, transformed)
