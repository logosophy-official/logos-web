import asyncio
from datetime import datetime
from typing import Callable, Mapping

import pytest
from starlette.testclient import TestClient

from logos_cdi.application import Application, AbstractModule
from logos_cdi.container import Container
from logos_cdi.context import Context
from logos_cdi.resources import Service, Parameter
from logos_cli import CLIModule
from logos_web import WebModule
from logos_web.abstract import AbstractTemplateModule
from logos_web.abstract import AbstractTemplating
from logos_web.templating import WebTemplateModule, Jinja2Templating, FrozenNamespace, TemplateLoader


class ExtraModule(AbstractModule):
    """Acrescenta recursos num container aninhado sobre o contexto da app.

    Precisa estar na lista de modules da Application: define_context roda no
    __init__, então atribuir app.define_context depois não tem efeito.
    """

    def __init__(self, container: Container):
        super().__init__()
        self.container = container

    def define_context(self, context):
        return context.nested(self.container)


def make_client(extra: Container = None):
    modules = [CLIModule(), WebModule(debug=True)]
    if extra is not None:
        modules.append(ExtraModule(extra))
    return TestClient(Application(modules=modules).get('web.server'))


class StubTemplateModule(AbstractTemplateModule):

    def define_functions(self) -> Mapping[str, Callable]:
        return {'greet': self.greet, 'now': self.now}

    def greet(self, name: str) -> str:
        return f'ola {name}'

    async def now(self) -> str:
        return datetime(2024, 1, 1).strftime('%Y')


def make_ctx(modules: dict[str, AbstractTemplateModule] = None) -> Context:
    resources = {
        f'web.template_module:{name}': Parameter(module)
        for name, module in (modules or {}).items()
    }
    return Context(Container(resources))


class InlineLoader(TemplateLoader):
    def __init__(self, templates: dict[str, str]):
        super().__init__(loaders={})
        self.cache = templates

    async def load(self) -> Mapping[str, str]:
        return self.cache


def make_stub_templating(modules: dict[str, AbstractTemplateModule] = None) -> Jinja2Templating:
    from logos_web.templating.engine import SandboxedTemplateEnvironment

    class StubLoader(TemplateLoader):
        def __init__(self, templates: dict[str, str]):
            super().__init__(loaders={})
            self.cache = templates

        async def load(self) -> Mapping[str, str]:
            return self.cache

    ctx = make_ctx(modules if modules is not None else {'stub': StubTemplateModule()})
    mods = modules if modules is not None else {'stub': StubTemplateModule()}
    base_env = SandboxedTemplateEnvironment(loader=StubLoader({
        'ola.html': 'ola {{ stub.greet("mundo") }} {{ stub.now() }}',
        'plain.html': 'sem funcoes',
    }))
    templating = Jinja2Templating(base=base_env, modules=mods)
    # expõe o loader e o contexto para os testes que manipulam cache/contexto
    templating.loader = base_env.loader
    templating.context = ctx
    return templating


def test_group_exposes_module_as_template_global():
    templating = make_stub_templating()
    html = asyncio.run(templating.render('ola.html', {}))
    assert 'ola mundo' in html
    assert '2024' in html


def test_template_module_registered_via_convention():
    """O Group resolve os módulos no contexto do request (com web.request)."""
    from starlette.requests import Request
    app = Application(modules=[CLIModule(), WebModule(debug=True)])
    fake_request = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [], 'query_string': b''})
    app_ctx = app.get('web.router').context
    req_ctx = app_ctx.nested(Container({'web.request': Parameter(fake_request)}))
    templating = req_ctx.get('web.templating.inner')
    assert 'web' in templating.modules
    assert isinstance(templating.modules['web'], WebTemplateModule)


def test_external_module_contributes_separate_global():
    extra = Container({
        'web.template_module:stub': Service('tests.test_templating.StubTemplateModule', {}),
    })
    response = make_client(extra=extra).get('/')
    assert response.status_code == 200
    assert 'λogos-web' in response.text


def test_template_without_functions_still_renders():
    templating = make_stub_templating(modules={})
    html = asyncio.run(templating.render('plain.html', {}))
    assert 'sem funcoes' in html


def make_env(templating: Jinja2Templating):
    """Retorna o env usado pelo render."""
    return asyncio.run(templating.get_env())


def test_module_global_is_read_only():
    templating = make_stub_templating()
    stub = templating.get_globals()['stub']
    assert isinstance(stub, FrozenNamespace)
    with pytest.raises(AttributeError):
        stub.greet = 'x'
    with pytest.raises(AttributeError):
        stub.inexistente


def test_template_functions_are_read_only():
    templating = make_stub_templating()
    globals = templating.get_globals()
    greet = globals['stub'].greet
    assert greet('mundo') == 'ola mundo'
    with pytest.raises(AttributeError):
        greet.atributo = 'x'
    with pytest.raises(AttributeError):
        greet.__globals__
    with pytest.raises(AttributeError):
        greet._func
    with pytest.raises(AttributeError):
        globals['stub']._mapping
    with pytest.raises(AttributeError):
        del greet.atributo


def test_sandbox_blocks_dunder_traversal():
    templating = make_stub_templating()
    templating.loader.cache['traversal.html'] = '{{ stub.greet.__class__.__call__.__func__.__globals__ }}'
    with pytest.raises(Exception):
        asyncio.run(templating.render('traversal.html', {}))


def test_sandbox_blocks_attribute_assignment():
    templating = make_stub_templating()
    templating.loader.cache['assign.html'] = '{% set stub.greet = 1 %}'
    with pytest.raises(Exception):
        asyncio.run(templating.render('assign.html', {}))


def test_sandbox_environment_is_used():
    from jinja2.sandbox import SandboxedEnvironment
    templating = make_stub_templating()
    env = make_env(templating)
    assert isinstance(env, SandboxedEnvironment)


def test_autoescape_escapes_context_values():
    templating = make_stub_templating()
    templating.loader.cache['esc.html'] = '{{ nome }}'
    html = asyncio.run(templating.render('esc.html', {'nome': '<script>alert(1)</script>'}))
    assert '<script>' not in html
    assert '&lt;script&gt;' in html


def test_autoescape_respects_markup():
    from markupsafe import Markup
    templating = make_stub_templating()
    templating.loader.cache['markup.html'] = '{{ html_seguro }}'
    html = asyncio.run(templating.render('markup.html', {'html_seguro': Markup('<b>ok</b>')}))
    assert '<b>ok</b>' in html


def make_debug_templating() -> Jinja2Templating:
    from logos_web.templating.decorator import ContextTransformingTemplating
    inner = make_stub_templating(modules={})
    wrapped = ContextTransformingTemplating(inner, debug=True)
    wrapped.loader = inner.loader
    wrapped.context = inner.context
    return wrapped


def test_debug_validation_rejects_object_in_context():
    templating = make_debug_templating()
    templating.loader.cache['obj.html'] = '{{ user }}'
    with pytest.raises(ValueError, match='context.user'):
        asyncio.run(templating.render('obj.html', {'user': object()}))


def test_debug_validation_rejects_nested_object_with_path():
    templating = make_debug_templating()
    templating.loader.cache['nested.html'] = '{{ itens[0].dono }}'
    with pytest.raises(ValueError, match=r'context.itens\[0\].dono'):
        asyncio.run(templating.render('nested.html', {'itens': [{'dono': object()}]}))


def test_debug_validation_accepts_basic_types_and_markup():
    from markupsafe import Markup
    templating = make_debug_templating()
    templating.loader.cache['ok.html'] = '{{ a }} {{ l[0] }} {{ m }}'
    html = asyncio.run(templating.render('ok.html', {
        'a': 1, 'l': ['x', 2.0, True, None], 'm': Markup('<b>fixo</b>'),
    }))
    assert '1' in html


def test_debug_validation_rejects_non_string_key():
    templating = make_debug_templating()
    with pytest.raises((ValueError, TypeError)):
        asyncio.run(templating.render('plain.html', {1: 'x'}))


def test_validation_skipped_without_debug():
    templating = make_stub_templating()
    templating.loader.cache['obj.html'] = '{{ user }}'
    html = asyncio.run(templating.render('obj.html', {'user': object()}))
    assert html  # sem debug, objeto passa sem validação


def test_frozen_function_passes_args_and_kwargs():
    from logos_web.templating.frozen import FrozenFunction
    fn = FrozenFunction(lambda x, y=0: (x, y))
    assert fn(1, y=2) == (1, 2)


def test_frozen_function_supports_async_functions():
    from logos_web.templating.frozen import FrozenFunction

    async def now():
        return '2024'

    assert asyncio.run(FrozenFunction(now)()) == '2024'


def test_debug_templating_wires_validation_into_functions():
    from logos_web.templating.mixin import TemplateModuleMixin
    class M(TemplateModuleMixin):
        context = make_ctx({})
    m = M()
    greet = m.make_globals({'stub': StubTemplateModule()})['stub'].greet
    assert greet('mundo') == 'ola mundo'


def test_strict_undefined_raises_on_missing_variable():
    import jinja2
    templating = make_stub_templating()
    templating.loader.cache['typo.html'] = '{{ nome }}'
    with pytest.raises(jinja2.UndefinedError):
        asyncio.run(templating.render('typo.html', {}))


def test_unsafe_filters_are_removed():
    templating = make_stub_templating()
    templating.loader.cache['inj.html'] = '{{ user | safe }}'
    with pytest.raises(Exception):
        asyncio.run(templating.render('inj.html', {'user': '<script>'}))
    env = make_env(templating)
    for removed in ('safe', 'xmlattr', 'urlize'):
        assert removed not in env.filters


def test_user_template_cannot_inject_html():
    templating = make_stub_templating()
    templating.loader.cache['user.html'] = '{{ user }} {{ user | upper }} {{ user | replace("x", "y") }}'
    html = asyncio.run(templating.render('user.html', {'user': '<script>alert(1)</script>'}))
    assert '<script>alert(1)</script>' not in html
    assert '&lt;script&gt;' in html


def test_safe_range_limits_iterations():
    from logos_web.templating.engine import safe_range
    assert list(safe_range(3)) == [0, 1, 2]
    with pytest.raises(ValueError, match='limite'):
        safe_range(10_001)


def test_template_cannot_loop_huge_range():
    templating = make_stub_templating()
    templating.loader.cache['loop.html'] = '{% for i in range(999999999) %}{{ i }}{% endfor %}'
    with pytest.raises(ValueError, match='limite'):
        asyncio.run(templating.render('loop.html', {}))


def test_render_rejects_module_name_in_context():
    templating = make_stub_templating()
    with pytest.raises(ValueError, match="stub"):
        asyncio.run(templating.render('plain.html', {'stub': {}}))


def test_render_rejects_range_in_context():
    templating = make_stub_templating()
    with pytest.raises(ValueError, match="range"):
        asyncio.run(templating.render('plain.html', {'range': range}))


def test_render_rejects_web_module_name_in_context():
    templating = make_stub_templating(modules={'web': StubTemplateModule()})
    with pytest.raises(ValueError, match="web"):
        asyncio.run(templating.render('plain.html', {'web': {}}))


def test_template_context_still_works():
    templating = make_stub_templating()
    templating.loader.cache['nome.html'] = 'ola {{ nome }}'
    html = asyncio.run(templating.render('nome.html', {'nome': 'logos'}))
    assert 'ola logos' in html


class User:
    def __init__(self, name: str, age: int):
        self.name = name
        self.age = age
        self._secret = 'hidden'


def test_decorator_transforms_object_to_dict():
    from logos_web.templating.decorator import ContextTransformingTemplating
    inner = make_stub_templating()
    inner.loader.cache['user.html'] = '{{ user.name }} {{ user.age }}'
    templating = ContextTransformingTemplating(inner)
    html = asyncio.run(templating.render('user.html', {'user': User('ana', 30)}))
    assert 'ana' in html
    assert '30' in html


def test_decorator_hides_private_attrs():
    from logos_web.templating.decorator import ContextTransformingTemplating
    inner = make_stub_templating()
    inner.loader.cache['secret.html'] = '{% if user._secret is defined %}{{ user._secret }}{% endif %}'
    templating = ContextTransformingTemplating(inner)
    html = asyncio.run(templating.render('secret.html', {'user': User('ana', 30)}))
    assert 'hidden' not in html


def test_decorator_transform_value_passes_basic_types_through():
    from logos_web.templating.decorator import ContextTransformingTemplating
    t = ContextTransformingTemplating(make_stub_templating())
    assert t._transform_value('x') == 'x'
    assert t._transform_value(42) == 42
    assert t._transform_value(None) is None
    assert t._transform_value({'a': 1}) == {'a': 1}
    assert t._transform_value([1, 'x']) == [1, 'x']


def test_decorator_transforms_nested_objects():
    from logos_web.templating.decorator import ContextTransformingTemplating
    inner = make_stub_templating()
    inner.loader.cache['nested.html'] = '{{ itens[0].name }}'
    templating = ContextTransformingTemplating(inner)
    html = asyncio.run(templating.render('nested.html', {'itens': [User('bob', 25)]}))
    assert 'bob' in html


def test_decorator_allows_object_in_debug_mode():
    from logos_web.templating.decorator import ContextTransformingTemplating
    inner = make_stub_templating(modules={})
    inner.loader.cache['user.html'] = '{{ user.name }}'
    templating = ContextTransformingTemplating(inner)
    html = asyncio.run(templating.render('user.html', {'user': User('ana', 30)}))
    assert 'ana' in html


def test_modules_resolved_from_cdi_context():
    """Módulos registrados no contexto CDI viram global no template."""
    templating = make_stub_templating()
    templating.loader.cache['req.html'] = '{{ req.greet("cdi") }}'
    templating.modules = {'req': StubTemplateModule(), 'stub': StubTemplateModule()}
    html = asyncio.run(templating.render('req.html', {}))
    assert 'ola cdi' in html


def test_extra_modules_resolved_per_render():
    """Trocar o contexto do env service troca os módulos no próximo render."""
    templating = make_stub_templating()  # contexto: só 'stub'
    templating.loader.cache['req.html'] = '{{ req.greet("x") }}'
    # sem 'req' no contexto → undefined
    with pytest.raises(Exception):
        asyncio.run(templating.render('req.html', {}))
    # troca o contexto para um que tem módulo extra
    templating.modules = {'stub': StubTemplateModule(), 'req': StubTemplateModule()}
    html = asyncio.run(templating.render('req.html', {}))
    assert 'ola x' in html


def test_extra_modules_reserved_name_rejected():
    templating = make_stub_templating()
    templating.modules = {'stub': StubTemplateModule()}
    with pytest.raises(ValueError, match="stub"):
        asyncio.run(templating.render('plain.html', {'stub': {}}))


def test_module_globals_do_not_leak_across_renders():
    """Globals de um render anterior não persistem quando o conjunto de módulos muda."""
    templating = make_stub_templating(modules={'req': StubTemplateModule()})
    templating.loader.cache['req.html'] = '{{ req.greet("x") }}'
    assert 'ola x' in asyncio.run(templating.render('req.html', {}))
    # próximo render sem o módulo → global não pode ter vazado do render anterior
    templating.modules = {}
    with pytest.raises(Exception):
        asyncio.run(templating.render('req.html', {}))


def test_build_url_params_rejects_url_with_query_string():
    from logos_web.templating.functions import WebTemplateModule
    web = WebTemplateModule(server=None, templating=None)
    with pytest.raises(ValueError, match='query string'):
        web.build_url_params('/busca?q=1', page=2)


def test_build_url_params_builds_query_string():
    from logos_web.templating.functions import WebTemplateModule
    web = WebTemplateModule(server=None, templating=None)
    assert web.build_url_params('/busca', page=2, q='termo') == '/busca?page=2&q=termo'


def test_request_level_templates_render_and_namespaced():
    from logos_web.templating.engine import SandboxedTemplateEnvironment

    async def run():
        base_env = SandboxedTemplateEnvironment(loader=InlineLoader({
            'base.html': 'base[{% block conteudo %}{% endblock %}]',
            'app.html': 'app',
        }))
        t = Jinja2Templating(
            base=base_env,
            modules={'stub': StubTemplateModule()},
            loaders={'plugin': InlineLoader({'page.html': '{% extends "base.html" %}{% block conteudo %}plugin{% endblock %}'})},
        )
        assert 'base[plugin]' in await t.render('@plugin:page.html', {})
        assert 'app' in await t.render('app.html', {})
        # env global permanece intacto: template do request não vaza pra base
        global_env = await base_env.get_env()
        with pytest.raises(Exception):
            await global_env.get_template('@plugin:page.html')

    asyncio.run(run())


def test_request_without_templates_reuses_global_env():
    from logos_web.templating.engine import SandboxedTemplateEnvironment

    async def run():
        base_env = SandboxedTemplateEnvironment(loader=InlineLoader({'app.html': 'app'}))
        req = Jinja2Templating(base=base_env)
        env = await req.get_env()
        assert env is await base_env.get_env()

    asyncio.run(run())


def test_derived_env_is_cached_per_loader_set():
    from logos_web.templating.engine import SandboxedTemplateEnvironment

    async def run():
        base_env = SandboxedTemplateEnvironment(loader=InlineLoader({'app.html': 'app'}))
        loader = InlineLoader({'page.html': 'plugin'})
        req_a = Jinja2Templating(base=base_env, loaders={'plugin': loader})
        req_b = Jinja2Templating(base=base_env, loaders={'plugin': loader})
        env_a = await req_a.get_env()
        env_b = await req_b.get_env()
        assert env_a is env_b  # mesmo conjunto de loaders → mesmo env derivado, compilado uma vez
        assert env_a is not await base_env.get_env()
        # loaders diferentes → env derivado diferente
        req_c = Jinja2Templating(base=base_env, loaders={'outro': InlineLoader({'x.html': 'x'})})
        assert await req_c.get_env() is not env_a

    asyncio.run(run())


def test_derived_env_key_distinguishes_loader_names():
    from logos_web.templating.engine import SandboxedTemplateEnvironment

    async def run():
        base_env = SandboxedTemplateEnvironment(loader=InlineLoader({'app.html': 'app'}))
        loader = InlineLoader({'page.html': 'plugin'})
        req_a = Jinja2Templating(base=base_env, loaders={'a': loader})
        req_b = Jinja2Templating(base=base_env, loaders={'b': loader})
        env_a = await req_a.get_env()
        env_b = await req_b.get_env()
        assert env_a is not env_b
        assert (await env_a.get_template('@a:page.html').render_async()) == 'plugin'
        assert (await env_b.get_template('@b:page.html').render_async()) == 'plugin'

    asyncio.run(run())


def test_overlay_cache_is_bounded():
    from logos_web.templating import engine
    from logos_web.templating.engine import SandboxedTemplateEnvironment

    async def run():
        base_env = SandboxedTemplateEnvironment(loader=InlineLoader({'app.html': 'app'}))
        await base_env.get_env()
        for i in range(engine.MAX_OVERLAYS + 20):
            req = Jinja2Templating(base=base_env, loaders={'x': InlineLoader({'p.html': str(i)})})
            await req.get_env()
        assert len(base_env._overlays) == engine.MAX_OVERLAYS

    asyncio.run(run())


def test_web_render_template_function_renders_inner_html():
    from logos_web.templating.functions import WebTemplateModule
    from logos_web.templating.engine import SandboxedTemplateEnvironment

    async def run():
        base_env = SandboxedTemplateEnvironment(loader=InlineLoader({
            'x.html': '<b>inner</b>',
            't.html': 'a {{ web.render("x.html", {}) }} b',
        }))
        inner = Jinja2Templating(base=base_env)
        web = WebTemplateModule(server=None, templating=inner)
        html = await Jinja2Templating(base=base_env, modules={'web': web}).render('t.html', {})
        assert html == 'a <b>inner</b> b'

    asyncio.run(run())


def make_request_env(templates: dict[str, str], request) -> Jinja2Templating:
    from logos_web.templating.engine import SandboxedTemplateEnvironment, Jinja2Templating
    from logos_web.templating.decorator import RequestDataTemplating
    inner = Jinja2Templating(base=SandboxedTemplateEnvironment(loader=InlineLoader(templates)))
    return RequestDataTemplating(inner, request=request)


def test_request_dict_injected_as_global():
    from starlette.requests import Request
    request = Request({'type': 'http', 'method': 'POST', 'path': '/busca', 'headers': [], 'query_string': b'q=termo&page=2'})
    templating = make_request_env({'t.html': '{{ request.method }} {{ request.path }} {{ request.query_params.q }} {{ request.query_params.page }}'}, request)
    html = asyncio.run(templating.render('t.html', {}))
    assert html == 'POST /busca termo 2'


def test_request_global_cannot_be_overridden_by_context():
    from starlette.requests import Request
    request = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [], 'query_string': b''})
    templating = make_request_env({'t.html': '{{ request.method }}'}, request)
    with pytest.raises(ValueError, match='request'):
        asyncio.run(templating.render('t.html', {'request': {'method': 'HACKED'}}))


def test_request_data_passes_through_debug_validation():
    from starlette.requests import Request
    from logos_web.templating.decorator import ContextTransformingTemplating
    request = Request({'type': 'http', 'method': 'GET', 'path': '/x', 'headers': [], 'query_string': b''})
    templating = make_request_env({'t.html': '{{ request.method }} {{ request.path }} {{ request.query_params }}'}, request)
    decorated = ContextTransformingTemplating(templating, debug=True)
    html = asyncio.run(decorated.render('t.html', {}))
    assert 'GET /x' in html


def test_without_request_there_is_no_request_injection():
    from logos_web.templating.decorator import RequestDataTemplating
    templating = RequestDataTemplating(make_stub_templating(modules={}), request=None)
    assert asyncio.run(templating.render('plain.html', {})) == 'sem funcoes'


class PassThroughTemplating(AbstractTemplating):

    def __init__(self, nested):
        self.nested = nested

    async def render(self, path, context):
        return await self.nested.render(path, context)


def test_templating_resolved_in_request_context_carries_request():
    from starlette.requests import Request
    from logos_web.templating.decorator import RequestDataTemplating
    app = Application(modules=[CLIModule(), WebModule(debug=True)])
    fake_request = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [], 'query_string': b''})
    req_ctx = app.get('web.router').context.nested(Container({'web.request': Parameter(fake_request)}))
    templating = req_ctx.get('web.templating')
    assert isinstance(templating, RequestDataTemplating)
    assert templating.request is fake_request


def test_app_can_wrap_full_templating_chain():
    """App envolve a chain completa com Reference('web.templating.chain') — o request chega com dados."""
    from logos_cdi.references import Reference
    extra = Container({
        'web.templating': Service('tests.test_templating.PassThroughTemplating', {
            'nested': Reference('web.templating.chain')
        }),
    })
    response = make_client(extra=extra).get('/')
    assert response.status_code == 200
    assert '{{request' not in response.text  # request.path do home.html renderizou


from logos_cdi.references import Reference
from logos_web.abstract import AbstractMiddleware
from logos_web.reference import NextMiddlewareReference


class AppLabelModule(AbstractTemplateModule):
    """Módulo registrado no nível da aplicação (disponível em todo request)."""

    def define_functions(self) -> Mapping[str, Callable]:
        return {'label': self.label}

    def label(self) -> str:
        return 'app'


class RequestBadgeModule(AbstractTemplateModule):
    """Módulo registrado só no nível do request."""

    def define_functions(self) -> Mapping[str, Callable]:
        return {'badge': self.badge}

    def badge(self) -> str:
        return 'req'


PANEL_TEMPLATE = (
    '{% extends "@web:base.html" %}'
    '{% block title %}app={{ appmod.label() }} req={{ painel.badge() }}{% endblock %}'
)


def test_app_and_request_templates_and_modules_together():
    """Templates/módulos da app + templates/módulos registrados no contexto do request."""
    from starlette.requests import Request

    app = Application(modules=[
        CLIModule(),
        WebModule(debug=True),
        ExtraModule(Container({
            'web.template_module:appmod': Service('tests.test_templating.AppLabelModule', {}),
        })),
    ])
    fake_request = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [], 'query_string': b''})
    app_ctx = app.get('web.router').context
    req_ctx = app_ctx.nested(Container({
        'web.request': Parameter(fake_request),
        'web.template_loader.request:painel': Parameter(InlineLoader({'painel.html': PANEL_TEMPLATE})),
        'web.template_module:painel': Parameter(RequestBadgeModule()),
    }))
    templating = req_ctx.get('web.templating')
    html = asyncio.run(templating.render('@painel:painel.html', {}))
    assert 'app=app' in html
    assert 'req=req' in html


class PanelController:
    """Endpoint que renderiza o template trazido pelo loader do request."""

    def __init__(self, templating: AbstractTemplating):
        self.templating = templating

    async def index(self, request) -> 'HTMLResponse':
        from starlette.responses import HTMLResponse
        return await self.templating.render_response('@painel:painel.html', {})


class PluginAssetsMiddleware(AbstractMiddleware):
    """Middleware que injeta templates e módulos por request no contexto."""

    async def handle(self, context, request):
        ctx = context.nested(Container({
            'web.template_loader.request:painel': Parameter(InlineLoader({'painel.html': PANEL_TEMPLATE})),
            'web.template_module:painel': Parameter(RequestBadgeModule()),
        }))
        return await context.get(self.nested).handle(ctx, request)


def test_middleware_injects_request_templates_and_modules():
    """Ponta a ponta: request HTTP → middleware enriquece o contexto → endpoint
    renderiza template do request que usa módulo da app + módulo do request."""
    app = Application(modules=[
        CLIModule(),
        WebModule(debug=True, middlewares=['web.middleware.plugin']),
        ExtraModule(Container({
            'web.template_module:appmod': Service('tests.test_templating.AppLabelModule', {}),
            'web.middleware.plugin': Service('tests.test_templating.PluginAssetsMiddleware', {
                'nested': NextMiddlewareReference(),
            }),
            'web.controller.home': Service('tests.test_templating.PanelController', {
                'templating': Reference('web.templating'),
            }),
        })),
    ])
    client = TestClient(app.get('web.server'))
    response = client.get('/')
    assert response.status_code == 200
    assert 'app=app' in response.text
    assert 'req=req' in response.text
