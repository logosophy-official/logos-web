import json

from logos_cdi.application import Application
from logos_cli import CLIModule
from logos_web import WebModule


def test_starlette_debug_is_off():
    app = Application(modules=[CLIModule(), WebModule(middlewares=['web.middleware.exception'])])
    assert app.get('starlette_instance').debug is False


def test_exception_middleware_returns_generic_500():
    import asyncio
    from logos_web.middleware import ExceptionHandlerMiddleware

    class Boom:
        async def handle(self, context, request):
            raise RuntimeError("segredo interno: /caminho/do/arquivo.py")

    class Ctx:
        def get(self, name):
            return Boom()

    middleware = ExceptionHandlerMiddleware(nested='web.endpoint')
    response = asyncio.run(middleware.handle(Ctx(), None))
    assert response.status_code == 500
    assert json.loads(response.body) == {"errors": {"server": ["Internal server error"]}}
    assert b"segredo" not in response.body
    assert b"arquivo.py" not in response.body
