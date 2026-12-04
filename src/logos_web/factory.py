from starlette.applications import Starlette
from logos_cdi.abstract import AbstractContext
from logos_web.abstract import  AbstractRouteRegister, AbstractRouter
from typing import Generator


class ServerFactory:

    def __init__(self, router_register: AbstractRouteRegister, router: AbstractRouter, server: Starlette):
        self.router_register = router_register
        self.router = router
        self.server = server


    def create(self, parameters) -> Generator[Starlette]:
        yield self.server
        self.router_register.define_routes(self.router)
