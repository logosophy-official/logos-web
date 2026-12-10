from dataclasses import dataclass
from typing import Any, Mapping

from logos_web.abstract import AbstractEventSubscriber


@dataclass(frozen=True)
class Event:
    """Dado puro publicado no barramento: nome do evento e payload básico."""

    name: str
    payload: Mapping[str, Any]


class EventDispatcher:
    """Publica eventos para o handler declarado por cada subscriber.

    Monta o registro ``evento -> handler`` a partir dos subscribers (um
    handler por evento); evento sem handler é no-op e evento com dois
    handlers declarados é ``ValueError`` na instanciação — falha no boot,
    com o nome do subscriber culpado.
    """

    def __init__(self, subscribers: Mapping[str, AbstractEventSubscriber]):
        self._handlers: dict[str, Any] = {}
        for name, subscriber in subscribers.items():
            for event_name, handler in subscriber.define_listeners().items():
                if event_name in self._handlers:
                    raise ValueError(f"evento '{event_name}' já tem handler (subscriber '{name}')")
                self._handlers[event_name] = handler

    async def publish(self, event: Event) -> None:
        handler = self._handlers.get(event.name)
        if handler is not None:
            await handler(event)
