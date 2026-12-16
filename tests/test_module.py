import sys
from argparse import ArgumentParser

from logos_cdi.application import Application

from logos_cli import CLIModule
from logos_cli.delegator import DelegatorCommand
from logos_web import WebModule
from logos_web.commands import ServerRunCommand


def make_app():
    return Application(modules=[CLIModule(), WebModule(debug=True)])


def test_module_registers_server_run_command():
    app = make_app()
    delegator = app.get('cli.command')
    assert isinstance(delegator, DelegatorCommand)
    assert set(delegator.commands.keys()) == {'server:run', 'collect:skills'}
    assert isinstance(delegator.commands['server:run'], ServerRunCommand)


def test_server_run_command_default_arguments():
    cmd = ServerRunCommand(WebModule(debug=True))
    parser = ArgumentParser()
    cmd.define_arguments(parser)
    args = parser.parse_args([])
    assert args.port == 8000
    assert args.host == '127.0.0.1'
    assert args.workers == 1
    assert args.reload is False
    assert args.log_level == 'info'


def test_server_run_command_custom_arguments():
    cmd = ServerRunCommand(WebModule(debug=True))
    parser = ArgumentParser()
    cmd.define_arguments(parser)
    args = parser.parse_args(['--port', '9000', '--host', '0.0.0.0', '--workers', '4', '--reload', '--log-level', 'debug'])
    assert args.port == 9000
    assert args.host == '0.0.0.0'
    assert args.workers == 4
    assert args.reload is True
    assert args.log_level == 'debug'


def test_server_run_command_execute_calls_uvicorn(monkeypatch):
    """execute() deve chamar uvicorn.run com os argumentos parseados."""
    calls = {}

    def fake_run(**kwargs):
        calls.update(kwargs)

    monkeypatch.setattr('uvicorn.run', fake_run)
    monkeypatch.setattr(sys, 'argv', ['logos', 'server:run', '--port', '7777'])

    make_app().get('cli.command').execute()

    assert calls['port'] == 7777
    assert calls['app'] == 'logos_web.asgi:app'
    assert calls['host'] == '127.0.0.1'
    assert calls['workers'] == 1
    assert calls['reload'] is False


def test_server_run_command_sets_log_level_env(monkeypatch):
    """execute() deve propagar --log-level para LOG_LEVEL (lido pelo asgi.py)."""
    import os

    monkeypatch.setattr('uvicorn.run', lambda **kwargs: None)
    monkeypatch.setattr(sys, 'argv', ['logos', 'server:run', '--log-level', 'debug'])
    monkeypatch.delenv('LOG_LEVEL', raising=False)

    make_app().get('cli.command').execute()

    assert os.environ['LOG_LEVEL'] == 'DEBUG'
