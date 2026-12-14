from logos_cdi.references import Reference, Decorated, CurrentContext, Group
from logos_cdi.abstract import AbstractContext
from logos_cdi.application import AbstractModule
from logos_cdi.builder import ContextBuilder
from typing import List


class WebModule(AbstractModule):

    def __init__(self, middlewares: List[str] = None, debug: bool = False):
        super().__init__()
        self.middlewares = middlewares or []
        self.debug = debug

    def define_context(self, context: AbstractContext) -> AbstractContext:
        builder = self._base_resources(context)
        builder = self._middleware_resources(builder)
        if self.debug:
            builder = self._debug_resources(context, builder)
        return builder.build()

    def _base_resources(self, context: AbstractContext) -> ContextBuilder:
        return ContextBuilder(context) \
            .add_singleton('starlette_instance', 'starlette.applications.Starlette', {
                'debug': self.debug
            }) \
            .add_service('cli.command:server:run', 'logos_web.commands.ServerRunCommand', {
                'main_module': Reference('application')
            }) \
            .add_singleton('web.template_loader:web', 'logos_web.templating.loaders.DirectoryTemplateLoader', {
                'path': self.dirname / 'templates'
            }) \
            .add_singleton('web.template_loader', 'logos_web.templating.loaders.TemplateLoader', {
                'loaders': Group(r'^web.template_loader:(?P<name>.+)')
            }) \
            .add_singleton('web.environment.application', 'logos_web.templating.engine.SandboxedTemplateEnvironment', {
                'loader': Reference('web.template_loader'),
            }) \
            .add_service('web.environment.request', 'logos_web.templating.engine.RequestTemplateEnvironment', {
                'nested': Reference('web.environment.application'),
                'modules': Group(r'^web\.template_module\:(?P<name>.+)$'),
                'debug': self.debug
            }) \
            .add_service('web.templating', 'logos_web.templating.engine.Jinja2Templating', {
                'env': Reference('web.environment.request'),
                'debug': self.debug
            }) \
            .add_service('web.template_module:web', 'logos_web.templating.functions.EmptyTemplateModule', {}) \
            .add_singleton('web.router', 'logos_web.router.Router', {
                'context': CurrentContext(),
                'server': Reference('starlette_instance')
            }) \
            .add_singleton('web.server_factory', 'logos_web.factory.ServerFactory', {
                'router_register': Reference('web.router_register'),
                'server': Reference('starlette_instance'),
                'router': Reference('web.router')
            }) \
            .add_singleton('web.router_register', 'logos_web.register.RouterRegister', {
                'parent': Decorated(context)
            })

    def _middleware_resources(self, builder: ContextBuilder) -> ContextBuilder:
        from logos_cdi.resources import Singleton
        from logos_cdi.references import Method
        from logos_web.reference import NextMiddlewareReference

        builder \
            .add_singleton('web.middleware_resolver', 'logos_web.middleware.MiddlewareResolver', {
                'middlewares': self.middlewares
            }) \
            .add_singleton('web.middleware.logging', 'logos_web.middleware.LoggingMiddleware', {
                'nested': NextMiddlewareReference()
            }) \
            .add_service('web.middleware.exception', 'logos_web.middleware.ExceptionMiddleware', {
                'nested': NextMiddlewareReference(),
                'templating': Reference('web.templating'),
                'debug': self.debug
            }) \
            .add('web.server', Singleton(Method('web.server_factory', 'create'), {}))
        return builder

    def _debug_resources(self, context: AbstractContext, builder: ContextBuilder) -> ContextBuilder:
        return builder \
            .add_singleton('web.router_register', 'logos_web.register.YamlRouteRegister', {
                'path': self.dirname / 'routes.yml',
                'parent': Decorated(context)
            }) \
            .add_service('web.template_module:web', 'logos_web.templating.functions.WebTemplateModule', {
                'server': Reference('starlette_instance'),
                'templating': Reference('web.templating'),
                'request': Reference('web.request')
            }) \
            .add_service('web.controller.home', 'logos_web.controller.HomeController', {
                'templating': Reference('web.templating'),
                'context': CurrentContext()
            })
