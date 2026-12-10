from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional

from logos_web.abstract import AbstractEventSubscriber


@dataclass(frozen=True)
class Event:
    """Dado puro publicado no barramento: nome do evento e payload básico."""

    name: str
    payload: Mapping[str, Any]


class EventDispatcher:
    """Publica eventos para os handlers declarados, encadeando contextos.

    Cada nível do CDI registra o seu dispatcher com os subscribers locais
    e delega ao dispatcher do contexto pai. O ``publish`` executa os
    handlers locais primeiro (ordem alfabética por subscriber, nunca a
    ordem de registro dos módulos) e então propaga ao pai.
    """

    def __init__(self, subscribers: Mapping[str, AbstractEventSubscriber] = None,
                 parent: Optional['EventDispatcher'] = None):
        self._local: dict[str, list[Callable]] = {}
        for name, subscriber in sorted((subscribers or {}).items()):
            for event_name, handler in subscriber.define_listeners().items():
                self._local.setdefault(event_name, []).append(handler)
        self._parent = parent

    async def publish(self, event: Event) -> None:
        for handler in self._local.get(event.name, []):
            await handler(event)
        if self._parent is not None:
            await self._parent.publish(event)
