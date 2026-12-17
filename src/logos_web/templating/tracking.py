import re
from collections.abc import Mapping
from typing import Any, Callable, Match, Optional

from markupsafe import escape

from logos_web.abstract import AbstractTemplating


class AccessTracker:

    """Registra os caminhos de contexto que um template realmente usou.

    Cada caminho é a folha consumida pelo template (ex.: ``context.user.nome``),
    gravada apenas no momento do uso (str, bool, iteração, comparação).
    """

    __slots__ = ('paths',)

    def __init__(self) -> None:
        self.paths: set[str] = set()

    def record(self, path: str) -> None:
        self.paths.add(path)


class TrackedValue:

    """Proxy de um valor de contexto que grava o próprio caminho ao ser usado.

    Acessos estruturais (atributo/item) apenas devolvem filhos envolvidos;
    a gravação acontece quando o template consome o valor (``{{ x }}`` usa
    ``__str__``, ``{% if x %}`` usa ``__bool__``, ``{% for %}`` usa
    ``__iter__``). Assim, chaves nunca lidas pelo template não são gravadas.
    """

    __slots__ = ('_value', '_path', '_tracker')

    def __init__(self, value: Any, path: str, tracker: AccessTracker) -> None:
        self._value = value
        self._path = path
        self._tracker = tracker

    def _touch(self) -> None:
        self._tracker.record(self._path)

    def _child(self, value: Any, path: str) -> 'TrackedValue':
        return TrackedValue(value, path, self._tracker)

    def __getattr__(self, name: str) -> Any:
        if name.startswith('_'):
            raise AttributeError(name)
        value = self._value
        if isinstance(value, Mapping):
            try:
                item = value[name]
            except KeyError:
                raise AttributeError(name) from None
        else:
            item = getattr(value, name)
        return self._child(item, f'{self._path}.{name}')

    def __getitem__(self, key: Any) -> Any:
        return self._child(self._value[key], f'{self._path}[{key!r}]')

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        self._touch()
        return self._value(*args, **kwargs)

    def __str__(self) -> str:
        self._touch()
        return str(self._value)

    def __repr__(self) -> str:
        self._touch()
        return repr(self._value)

    def __html__(self):
        self._touch()
        value = self._value
        html = getattr(value, '__html__', None)
        return html() if html is not None else escape(value)

    def __bool__(self) -> bool:
        self._touch()
        return bool(self._value)

    def __len__(self) -> int:
        self._touch()
        return len(self._value)

    def __iter__(self):
        self._touch()
        items = list(self._value)
        return iter([self._child(item, f'{self._path}[{index!r}]') for index, item in enumerate(items)])

    def __contains__(self, item: Any) -> bool:
        self._touch()
        return item in self._value

    def __eq__(self, other: Any) -> bool:
        self._touch()
        return self._value == other

    def __ne__(self, other: Any) -> bool:
        self._touch()
        return self._value != other

    def __lt__(self, other: Any) -> bool:
        self._touch()
        return self._value < other

    def __le__(self, other: Any) -> bool:
        self._touch()
        return self._value <= other

    def __gt__(self, other: Any) -> bool:
        self._touch()
        return self._value > other

    def __ge__(self, other: Any) -> bool:
        self._touch()
        return self._value >= other

    def __int__(self) -> int:
        self._touch()
        return int(self._value)

    def __float__(self) -> float:
        self._touch()
        return float(self._value)

    def __neg__(self) -> Any:
        self._touch()
        return -self._value

    def __add__(self, other: Any) -> Any:
        self._touch()
        return self._value + other

    def __radd__(self, other: Any) -> Any:
        self._touch()
        return other + self._value

    def __sub__(self, other: Any) -> Any:
        self._touch()
        return self._value - other

    def __rsub__(self, other: Any) -> Any:
        self._touch()
        return other - self._value

    def __mul__(self, other: Any) -> Any:
        self._touch()
        return self._value * other

    def __mod__(self, other: Any) -> Any:
        self._touch()
        return self._value % other


def tracked_context(context: Mapping[str, Any], tracker: AccessTracker) -> dict[str, Any]:
    """Envolve cada raiz do contexto em um ``TrackedValue``."""
    return {key: TrackedValue(value, f'context.{key}', tracker) for key, value in context.items()}


class AccessTrackingTemplating(AbstractTemplating):

    """Decorator de templating que expõe quais caminhos o template usou.

    ``render`` mantém o contrato de ``AbstractTemplating``; ``render_tracked``
    devolve ``(html, caminhos)`` para o consumidor decidir a chave/validade
    de um cache. Quando composto com ``ContextTransformingTemplating``, este
    decorator deve ser o mais interno, para rastrear o contexto já
    transformado em dados simples.
    """

    def __init__(self, nested: AbstractTemplating) -> None:
        super().__init__()
        self.nested = nested

    async def render(self, path: str, context: Mapping[str, Any]) -> str:
        html, _ = await self.render_tracked(path, context)
        return html

    async def render_tracked(self, path: str, context: Mapping[str, Any]) -> tuple[str, frozenset[str]]:
        tracker = AccessTracker()
        html = await self.nested.render(path, tracked_context(context, tracker))
        return html, frozenset(tracker.paths)


_PATH_TOKEN = re.compile(r'\.([^.\[]+)|\[([^\]]+)\]')


def _match_token(path: str) -> Optional[tuple[str, Optional[str], Optional[str], int]]:
    match: Optional[Match[str]] = _PATH_TOKEN.match(path)
    if match is None:
        return None
    return match.group(1), match.group(2), path[match.end():]


def resolve_path(context: Mapping[str, Any], path: str) -> Any:
    """Resolve um caminho gravado de volta ao valor atual do contexto.

    Suporta os formatos gerados por ``TrackedValue``: ``context.chave``,
    ``context.chave.atributo`` e ``context.chave[0]`` / ``context.chave['a']``.
    Levanta ``ValueError`` para caminhos fora do contexto.
    """

    prefix = 'context.'
    if not path.startswith(prefix):
        raise ValueError(f'caminho fora do contexto: {path}')
    rest = path[len(prefix):]
    head = re.match(r'[^.\[]+', rest)
    if head is None:
        raise ValueError(f'caminho inválido: {path}')
    value: Any = context[head.group(0)]
    rest = rest[head.end():]
    while rest:
        token = _match_token(rest)
        if token is None:
            raise ValueError(f'caminho inválido: {path}')
        name, item, rest = token
        if name is not None:
            value = value[name]
        else:
            key: Any = item
            if re.fullmatch(r'-?\d+', item):
                key = int(item)
            elif item.startswith("'") and item.endswith("'"):
                key = item[1:-1]
            value = value[key]
    return value
