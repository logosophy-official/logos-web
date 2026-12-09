from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient

from logos_cdi.abstract import AbstractContext
from logos_cdi.application import AbstractModule, Application
from logos_cdi.container import Container
from logos_cdi.resources import Service
from logos_cli import CLIModule
from logos_web import WebModule


def make_client() -> TestClient:
    app = Application(modules=[CLIModule(), WebModule()])
    return TestClient(app.get('web.server'))


def test_home_returns_html():
    response = make_client().get('/')
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/html')
    assert response.text.lstrip().lower().startswith('<!doctype html>')


def test_home_is_a_start_page():
    html = make_client().get('/').text
    assert '<title>λogos' in html
    assert 'servidor no ar' in html          # hero sobre a prancha cianotipo
    assert 'class="sheet"' in html           # folhas de papel sobre a prancha
    assert 'class="logos-hero"' in html      # hero do UI Kit v2.1
    assert 'class="lambda"' in html          # marca λ laranja
    assert 'class="terminal"' in html        # recorte de terminal


def test_home_shows_server_run_command():
    html = make_client().get('/').text
    assert 'logos server:run' in html


def test_home_lists_module_resources():
    html = make_client().get('/').text
    assert 'web.controller.page' in html
    assert 'web.server' in html
    assert 'cli.command:server:run' in html


def test_home_route_is_named():
    app = Application(modules=[CLIModule(), WebModule()])
    server = app.get('web.server')
    assert server.url_path_for('home') == '/'


class StubUserController:
    async def home(self, request: Request) -> PlainTextResponse:
        return PlainTextResponse('home do usuario')


class StubUserModule(AbstractModule):
    """Módulo do usuário: registrado após o WebModule, sobrescreve a home."""

    def define_context(self, context: AbstractContext) -> AbstractContext:
        return context.nested(Container({
            'web.controller.page': Service('test_home.StubUserController', {}),
        }))


def test_user_module_after_web_overrides_home():
    app = Application(modules=[CLIModule(), WebModule(), StubUserModule()])
    response = TestClient(app.get('web.server')).get('/')
    assert response.status_code == 200
    assert response.text == 'home do usuario'
