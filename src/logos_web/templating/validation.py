from typing import Any, Mapping

from markupsafe import Markup


def validate_value(value: Any, path: str = 'value') -> None:
    if isinstance(value, (str, int, float, bool)) or value is None or isinstance(value, Markup):
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f'chave não-string em {path}: {key!r}')
            validate_value(item, f'{path}.{key}')
        return
    if isinstance(value, (list, tuple, set)):
        for index, item in enumerate(value):
            validate_value(item, f'{path}[{index}]')
        return
    raise ValueError(f'tipo não permitido em {path}: {type(value).__name__}')


def validate_context(context: Mapping[str, Any], path: str = 'context') -> None:
    validate_value(context, path)
