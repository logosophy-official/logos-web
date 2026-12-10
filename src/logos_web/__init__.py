from logos_cdi.references import Reference, Decorated, CurrentContext, Method, Call, Group
from logos_cdi.abstract import AbstractContext
from logos_cdi.application import AbstractModule
from logos_cdi.container import Container
from logos_cdi.resources import ContextSingleton, Service, Singleton
from logos_web.reference import NextMiddlewareReference
from typing import List


class WebModule(AbstractModule):

    def __init__(self, middlewares: List[str] = None, debug: bool = False):
        super().__init__()
        self.middlewares = middlewares or []
        self.debug = debug

    def define_context(self, context: AbstractContext) -> AbstractContext:
        return context.nested(Container({
            'starlette_instance': Singleton('starlette.applications.Starlette', {
                'debug': self.debug
            }),
            'cli.command:server:run': Service('logos_web.commands.ServerRunCommand', {
                "main_module": Reference('application')
            }),
            'web.template_loader:web': Singleton('logos_web.templating.loaders.DirectoryTemplateLoader', {
                'path': self.dirname / 'templates'
            }),
            'web.template_loader': ContextSingleton('logos_web.templating.loaders.TemplateLoader', {
                'loaders': Group(r'^web.template_loader:(?P<name>.+)')
            }),
            'web.templating': ContextSingleton('logos_web.templating.engine.Jinja2Templating', {
                'loader': Reference('web.template_loader'),
                'modules': Group(r'^web\.template_module\:(?P<name>.+)$'),
                'debug': self.debug
            }),
            'web.template_module:web': Service('logos_web.templating.functions.WebTemplateModule', {}),
            'web.middleware_resolver': Singleton('logos_web.middleware.MiddlewareResolver', {
                'middlewares': self.middlewares
            }),
            'web.middleware.exception': Singleton('logos_web.middleware.ExceptionHandlerMiddleware', {
                'nested': NextMiddlewareReference(),
                'debug': self.debug,
                'page': Reference('web.controller.page')
            }),
            'web.middleware.logging': Singleton('logos_web.middleware.LoggingMiddleware', {
                'nested': NextMiddlewareReference()
            }),
            'web.router_register': Singleton('logos_web.register.YamlRouteRegister', {
                'path': self.dirname / 'routes.yml',
                'parent': Decorated(context)
            }),
            'web.router': Singleton('logos_web.router.Router', {
                'context': CurrentContext(),
                'server': Reference('starlette_instance')
            }),
            'web.server_factory': Singleton('logos_web.factory.ServerFactory', {
                'router_register': Reference('web.router_register'),
                'server': Reference('starlette_instance'),
                'router': Reference('web.router')
            }),
            'web.server': Singleton(Method('web.server_factory', 'create'), {}),
            'web.controller.home': Service('logos_web.controller.HomeController', {
                'templating': Reference('web.templating')
            }),
            'web.controller.page': Service('logos_web.controller.PageController', {
                'templating': Reference('web.templating')
            })
        }))
