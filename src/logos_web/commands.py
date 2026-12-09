from argparse import ArgumentParser
from os import environ
from logos_cli.abstract import AbstractCommand
from logos_cdi.application import AbstractModule
import uvicorn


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
        argument_parser.add_argument('--loop', type=str, default='uvloop', choices=['asyncio', 'uvloop'], help='Event loop implementation')
        argument_parser.add_argument('--http', type=str, default='httptools', choices=['auto', 'h11', 'httptools'], help='HTTP protocol implementation')
        argument_parser.add_argument('--no-access-log', action='store_true', help='Disable uvicorn access log')
        argument_parser.add_argument('--backlog', type=int, default=2048, help='Socket backlog size')
        argument_parser.add_argument('--limit-concurrency', type=int, default=None, help='Max simultaneous connections (None = unlimited)')
        argument_parser.add_argument('--timeout-keep-alive', type=int, default=5, help='Keep-alive timeout in seconds')
        super().define_arguments(argument_parser)

    def execute(self) -> None:
        if self.arguments.reload and self.arguments.workers > 1:
            raise ValueError('--reload e --workers > 1 sao mutuamente exclusivos no uvicorn')


        environ['LOGOS_APP_URL'] = self.arguments.app_url

        uvicorn.run(
            app="logos_web.asgi:app",
            host=self.arguments.host,
            port=self.arguments.port,
            workers=self.arguments.workers,
            reload=self.arguments.reload,
            loop=self.arguments.loop,
            http=self.arguments.http,
            access_log=not self.arguments.no_access_log,
            backlog=self.arguments.backlog,
            limit_concurrency=self.arguments.limit_concurrency,
            timeout_keep_alive=self.arguments.timeout_keep_alive,
        )

