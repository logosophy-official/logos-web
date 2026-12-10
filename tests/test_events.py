import asyncio

from starlette.testclient import TestClient

from logos_cdi.application import Application
from logos_cdi.container import Container
from logos_cdi.resources import Parameter
from logos_cli import CLIModule
from logos_web import WebModule
from logos_web.abstract import AbstractEventSubscriber
from logos_web.events import Event, EventDispatcher


class StubSubscriber(AbstractEventSubscriber):

    def __init__(self, listeners=None):
        self.calls: list[str] = []
        self._listeners = listeners or {}

    def define_listeners(self):
        return self._listeners

    def make_handler(self, tag: str):
        async def handler(event: Event) -> None:
            self.calls.append(tag)
        return handler


def test_dispatcher_delivers_event_to_listener():
    subscriber = StubSubscriber({'server.started': None})
    handler = subscriber.make_handler('started')
    subscriber._listeners = {'server.started': handler}
    dispatcher = EventDispatcher(subscribers={'stub': subscriber})
    asyncio.run(dispatcher.publish(Event('server.started', {})))
    assert subscriber.calls == ['started']


def test_event_without_listener_is_noop():
    dispatcher = EventDispatcher(subscribers={})
    asyncio.run(dispatcher.publish(Event('nada.aqui', {})))


def test_multiple_subscribers_same_event_run_alphabetically():
    order: list[str] = []

    def make(tag: str):
        async def handler(event: Event) -> None:
            order.append(tag)
        return handler

    a = StubSubscriber({'server.started': make('a')})
    b = StubSubscriber({'server.started': make('b')})
    dispatcher = EventDispatcher(subscribers={'b': b, 'a': a})
    asyncio.run(dispatcher.publish(Event('server.started', {})))
    assert order == ['a', 'b']


def test_local_handlers_run_before_parent():
    order: list[str] = []

    def make(tag: str):
        async def handler(event: Event) -> None:
            order.append(tag)
        return handler

    parent = EventDispatcher(subscribers={'p': StubSubscriber({'server.started': make('parent')})})
    child = EventDispatcher(subscribers={'c': StubSubscriber({'server.started': make('child')})}, parent=parent)
    asyncio.run(child.publish(Event('server.started', {})))
    assert order == ['child', 'parent']


def test_event_propagates_to_parent_without_local_listeners():
    parent_calls: list[str] = []

    async def parent_handler(event: Event) -> None:
        parent_calls.append('parent')

    parent = EventDispatcher(subscribers={'p': StubSubscriber({'server.started': parent_handler})})
    child = EventDispatcher(subscribers={}, parent=parent)
    asyncio.run(child.publish(Event('server.started', {})))
    assert parent_calls == ['parent']


LIFESPAN_SEEN: list[str] = []


class CaptureSubscriber(AbstractEventSubscriber):

    def define_listeners(self):
        return {
            'server.started': self.on_event,
            'server.stopped': self.on_event,
        }

    async def on_event(self, event: Event) -> None:
        LIFESPAN_SEEN.append(event.name)


class CaptureModule:

    def define_context(self, context):
        return context.nested(Container({
            'web.event_subscriber:capture': Parameter(CaptureSubscriber()),
        }))


def test_server_lifespan_publishes_events_via_context():
    LIFESPAN_SEEN.clear()
    app = Application(modules=[CaptureModule(), CLIModule(), WebModule()])
    client = TestClient(app.get('web.server'))
    with client:
        client.get('/')
    assert LIFESPAN_SEEN == ['server.started', 'server.stopped']
