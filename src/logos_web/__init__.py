from logos_cdi.references import Reference, Decorated, CurrentContext, Method, Group
from logos_cdi.abstract import AbstractContext
from logos_cdi.application import AbstractModule
from logos_cdi.builder import ContextBuilder
from logos_cdi.resources import Singleton
from logos_web.reference import NextMiddlewareReference, OptionalReference
from typing import List
from os import environ

class WebModule(AbstractModule):

    def __init__(self, middlewares: List[str] = None, debug: bool = environ.get('LOGOS_DEBUG', False) == 'True'):
        super().__init__()
        self.middlewares = middlewares or []
        self.debug = debug

    def define_context(self, context: AbstractContext) -> AbstractContext:
        builder = ContextBuilder(context) \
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
                'loader': Reference('web.template_loader')
           }) \
            .add_service('web.templating.inner', 'logos_web.templating.engine.Jinja2Templating', {
                'base': Reference('web.environment.application'),
                'modules': Group(r'^web\.template_module\:(?P<name>.+)$'),
                'loaders': Group(r'^web\.template_loader\.request\:(?P<name>.+)$')
            }) \
            .add_reference('web.templating', 'web.templating.inner') \
            .add_service('web.template_module:web', 'logos_web.templating.functions.EmptyTemplateModule', {}) \
            .add_context_singleton('web.middleware_resolver', 'logos_web.middleware.resolver.MiddlewareResolver', {
                'middlewares': self.middlewares
            }) \
            .add_context_singleton('web.middleware.logging', 'logos_web.middleware.logging.LoggingMiddleware', {
                'nested': NextMiddlewareReference()
            }) \
            .add_service('web.middleware.exception', 'logos_web.middleware.exception.ExceptionMiddleware', {
                'nested': NextMiddlewareReference(),
                'templating': Reference('web.templating'),
                'debug': self.debug
            }) \
            .add_singleton('web.router', 'logos_web.router.Router', {
                'context': CurrentContext(),
                'server': Reference('starlette_instance')
            }) \
            .add_singleton('web.server_factory', 'logos_web.factory.ServerFactory', {
                'router_register': Reference('web.router_register'),
                'server': Reference('starlette_instance'),
                'router': Reference('web.router')
            }) \
            .add('web.server', Singleton(Method('web.server_factory', 'create'), {})) \
            .add_singleton('web.router_register', 'logos_web.register.RouterRegister', {
                'parent': Decorated(context)
            }) \
            .add_service('web.templating.decorated', 'logos_web.templating.decorator.ContextTransformingTemplating', {
                'nested': Reference('web.templating.inner'),
                'debug': self.debug
            }) \
            .add_service('web.templating.chain', 'logos_web.templating.decorator.RequestDataTemplating', {
                'nested': Reference('web.templating.decorated'),
                'request': OptionalReference('web.request')
            }) \
            .add_reference('web.templating', 'web.templating.chain')

        if self.debug:
            builder \
                .add_singleton('web.router_register', 'logos_web.register.YamlRouteRegister', {
                    'path': self.dirname / 'routes.yml',
                    'parent': Decorated(context)
                }) \
                .add_service('web.template_module:web', 'logos_web.templating.functions.WebTemplateModule', {
                    'server': Reference('starlette_instance'),
                    'templating': Reference('web.templating')
                }) \
                .add_service('web.controller.home', 'logos_web.controller.HomeController', {
                    'templating': Reference('web.templating'),
                    'context': CurrentContext()
                })
        else:
            builder.add_reference('web.templating.decorated', 'web.templating.inner')

        return builder.build()
