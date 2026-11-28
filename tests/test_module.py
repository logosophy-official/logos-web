import sys

from logos_cdi.application import Application

from logos_cli import CLIModule
from logos_cli.delegator import DelegatorCommand
from logos_web import LogosWebModule
from logos_web.commands import HelloCommand


def make_app():
    return Application(modules=[CLIModule(), LogosWebModule()])


def test_module_registers_hello_command():
    app = make_app()
    delegator = app.get('cli.command')
    assert isinstance(delegator, DelegatorCommand)
    assert set(delegator.commands.keys()) == {'hello', 'collect:skills'}
    assert isinstance(delegator.commands['hello'], HelloCommand)


def test_hello_command_default_name(capsys, monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['logos', 'hello'])
    make_app().get('cli.command').execute()
    assert capsys.readouterr().out.strip() == 'Hello, Anonymous'


def test_hello_command_custom_name(capsys, monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['logos', 'hello', '--name', 'Elielton'])
    make_app().get('cli.command').execute()
    assert capsys.readouterr().out.strip() == 'Hello, Elielton'
