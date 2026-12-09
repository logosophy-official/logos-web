import inspect
from typing import Any, Callable, Mapping

from logos_web.templating.validation import validate_value


def _validated_await(coro) -> Any:
    """Aguarda a coroutine e valida o resultado com a regra de tipos básicos."""
    async def wrapper():
        value = await coro
        validate_value(value, 'retorno')
        return value
    return wrapper()


class FrozenNamespace:
    """Namespace somente leitura: acesso direto por atributo, sem escrita.

    O ``__getattr__`` resolve o nome no mapeamento interno, então o Jinja2
    acerta na primeira tentativa (sem cair no fallback de subscript do
    ``Environment.getattr``); o ``__setattr__`` bloqueia qualquer atribuição.
    """

    __slots__ = ('_mapping',)

    def __init__(self, mapping: Mapping[str, Any]):
        object.__setattr__(self, '_mapping', mapping)

    def __getattribute__(self, name: str) -> Any:
        if name.startswith('_') and name != '__class__':
            raise AttributeError('globals de template são somente leitura')
        return object.__getattribute__(self, name)

    def __getattr__(self, name: str) -> Any:
        try:
            return object.__getattribute__(self, '_mapping')[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError('globals de template são somente leitura')

    def __delattr__(self, name: str) -> None:
        raise AttributeError('globals de template são somente leitura')


class FrozenFunction:
    """Callable somente leitura: delega a chamada e bloqueia o resto.

    Impede que o template anexe atributos na função real ou alcance
    internos como ``__globals__``; apenas ``__call__`` vaza.

    Com ``debug=True`` valida argumentos e retorno com a mesma regra do
    contexto (``validate_value``): funções de template só recebem e
    devolvem tipos básicos ou ``Markup``.
    """

    __slots__ = ('_func', '_debug')

    def __init__(self, func: Callable, debug: bool = False):
        object.__setattr__(self, '_func', func)
        object.__setattr__(self, '_debug', debug)

    def __getattribute__(self, name: str) -> Any:
        if name.startswith('_') and name != '__class__':
            raise AttributeError('funções de template são somente leitura')
        return object.__getattribute__(self, name)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        debug = object.__getattribute__(self, '_debug')
        if debug:
            for index, arg in enumerate(args):
                validate_value(arg, f'args[{index}]')
            for key, value in kwargs.items():
                validate_value(value, f'kwargs[{key}]')
        result = object.__getattribute__(self, '_func')(*args, **kwargs)
        if debug:
            if inspect.iscoroutine(result):
                return _validated_await(result)
            validate_value(result, 'retorno')
        return result

    def __getattr__(self, name: str) -> Any:
        raise AttributeError('funções de template são somente leitura')

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError('funções de template são somente leitura')

    def __delattr__(self, name: str) -> None:
        raise AttributeError('funções de template são somente leitura')
