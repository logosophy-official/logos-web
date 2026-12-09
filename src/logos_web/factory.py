from typing import Generator

from starlette.applications import Starlette

from logos_cdi.abstract import AbstractContext
from logos_cdi.references import Method
from logos_web.abstract import  AbstractRouteRegister, AbstractRouter


class ServerFactory:

    def __init__(self, router_register: AbstractRouteRegister, router: AbstractRouter, server: Starlette):
        self.router_register = router_register
        self.router = router
        self.server = server


    def create(self, parameters) -> Generator[Starlette]:
        yield self.server
        self.router_register.define_routes(self.router)
        # Catch-all por último: só casa se nenhuma rota registrada atender.
        self.router.add_route(
            '/{full_path:path}',
            ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'],
            Method('web.controller.page', 'not_found'),
            name='not_found',
        )
