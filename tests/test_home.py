from starlette.testclient import TestClient

from logos_cdi.application import Application
from logos_cli import CLIModule
from logos_web import WebModule


def make_client() -> TestClient:
    app = Application(modules=[CLIModule(), WebModule()])
    return TestClient(app.get('web.server'))


def test_home_returns_html():
    response = make_client().get('/')
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/html')
    assert response.text.lstrip().startswith('<!DOCTYPE html>')


def test_home_is_a_start_page():
    html = make_client().get('/').text
    assert '<title>logos' in html
    assert 'The install worked.' in html    # hero estilo Mistral
    assert 'class="sunset-stripe"' in html   # faixa gradiente assinatura
    assert 'class="steps"' in html           # cards de próximos passos
    assert 'class="lambda"' in html          # marca λ no gradiente


def test_home_shows_server_run_command():
    html = make_client().get('/').text
    assert 'logos server:run' in html


def test_home_route_is_named():
    app = Application(modules=[CLIModule(), WebModule()])
    server = app.get('web.server')
    assert server.url_path_for('home') == '/'
