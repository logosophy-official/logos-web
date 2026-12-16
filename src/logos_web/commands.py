from argparse import ArgumentParser
from os import environ
from logos_cli.abstract import AbstractCommand
from logos_cdi.application import AbstractModule


class ServerRunCommand(AbstractCommand):

    def __init__(self, main_module: AbstractModule):
        super().__init__()
        self.main_module = main_module


    def define_arguments(self, argument_parser: ArgumentParser) -> None:
        argument_parser.add_argument('--app-url', type=str, default=environ.get('LOGOS_APP_URL', 'main:app'))
        argument_parser.add_argument('--port', type=int, default=8000, help='Port to run the server on')
        argument_parser.add_argument('--host', type=str, default='127.0.0.1', help='Host to run the server on')
        argument_parser.add_argument('--workers', type=int, default=1, help='Number of worker processes to run')
        argument_parser.add_argument('--reload', action='store_true', help='Enable auto-reload on code changes')
        argument_parser.add_argument('--log-level', type=str, default='info',
                                     choices=['debug', 'info', 'warning', 'error', 'critical'],
                                     help='Nivel de log no terminal (default: info)')
        super().define_arguments(argument_parser)

    def execute(self) -> None:
        import uvicorn

        if self.arguments.reload and self.arguments.workers > 1:
            raise ValueError('--reload e --workers > 1 sao mutuamente exclusivos no uvicorn')

        if self.arguments.reload:
            environ['LOGOS_DEBUG'] = 'True'

        environ['LOGOS_APP_URL'] = self.arguments.app_url
        environ['LOG_LEVEL'] = self.arguments.log_level.upper()

        uvicorn.run(
            app="logos_web.asgi:app",
            host=self.arguments.host,
            port=self.arguments.port,
            workers=self.arguments.workers,
            reload=self.arguments.reload
        )

