from starlette.testclient import TestClient

from logos_cdi.application import Application
from logos_cli import CLIModule
from logos_web import WebModule


def make_client() -> TestClient:
    app = Application(modules=[CLIModule(), WebModule(debug=True)])
    return TestClient(app.get('web.server'))


def test_home_returns_html():
    response = make_client().get('/')
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/html')
    assert response.text.lstrip().lower().startswith('<!doctype html>')


def test_home_is_a_start_page():
    html = make_client().get('/').text
    assert 'λogos-web' in html
    assert 'logos server:run' in html
    assert 'logos-table' in html            # tabela de recursos
    assert 'logos-footer' in html            # footer da prancha


def test_home_shows_server_run_command():
    html = make_client().get('/').text
    assert 'logos server:run' in html


def test_home_route_is_named():
    app = Application(modules=[CLIModule(), WebModule(debug=True)])
    server = app.get('web.server')
    assert server.url_path_for('home') == '/'
