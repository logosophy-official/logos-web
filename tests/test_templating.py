import asyncio
from datetime import datetime
from typing import Callable, Mapping

import pytest
from starlette.testclient import TestClient

from logos_cdi.application import Application
from logos_cdi.container import Container
from logos_cdi.context import Context
from logos_cdi.resources import Service, Parameter
from logos_cli import CLIModule
from logos_web import WebModule
from logos_web.abstract import AbstractTemplateModule
from logos_web.templating import AccessTrackingTemplating, resolve_path
from logos_web.templating import WebTemplateModule, Jinja2Templating, FrozenNamespace, TemplateLoader


def make_client(extra: Container = None):
    app = Application(modules=[CLIModule(), WebModule(debug=True)])
    if extra is not None:
        original_define = app.define_context
        def define_context(context):
            return original_define(context).nested(extra)
        app.define_context = define_context
    return TestClient(app.get('web.server'))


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


def make_stub_templating(modules: dict[str, AbstractTemplateModule] = None, debug: bool = False) -> Jinja2Templating:
    from logos_web.templating.engine import SandboxedTemplateEnvironment, RequestTemplateEnvironment

    class StubLoader(TemplateLoader):
        def __init__(self, templates: dict[str, str]):
            super().__init__(loaders={})
            self.cache = templates

        async def load(self) -> Mapping[str, str]:
            return self.cache

    ctx = make_ctx(modules if modules is not None else {'stub': StubTemplateModule()})
    base_env = SandboxedTemplateEnvironment(loader=StubLoader({
        'ola.html': 'ola {{ stub.greet("mundo") }} {{ stub.now() }}',
        'plain.html': 'sem funcoes',
    }))
    mods = modules if modules is not None else {'stub': StubTemplateModule()}
    request_env = RequestTemplateEnvironment(nested=base_env, modules=mods, debug=debug)
    templating = Jinja2Templating(env=request_env, debug=debug)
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
    base_ctx = app.get('web.environment.application').loader  # qualquer ref pra pegar o ctx base
    # pega o contexto base via um serviço que não precisa de request
    root_ctx = app.define_context.__self__ if hasattr(app.define_context, '__self__') else None
    # mais robusto: usa o contexto do templating registrado
    from logos_cdi.context import Context
    # cria contexto filho do app com web.request
    app_ctx = app.get('web.router').context
    req_ctx = app_ctx.nested(Container({'web.request': Parameter(fake_request)}))
    env = req_ctx.get('web.environment.request')
    assert 'web' in env.modules
    assert isinstance(env.modules['web'], WebTemplateModule)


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
    """Retorna o env com os globals do contexto atual (como o render faz)."""
    return asyncio.run(templating.env_service.get_env())


def test_module_global_is_read_only():
    templating = make_stub_templating()
    env = make_env(templating)
    stub = env.globals['stub']
    assert isinstance(stub, FrozenNamespace)
    with pytest.raises(AttributeError):
        stub.greet = 'x'
    with pytest.raises(AttributeError):
        stub.inexistente


def test_template_functions_are_read_only():
    templating = make_stub_templating()
    env = make_env(templating)
    greet = env.globals['stub'].greet
    assert greet('mundo') == 'ola mundo'
    with pytest.raises(AttributeError):
        greet.atributo = 'x'
    with pytest.raises(AttributeError):
        greet.__globals__
    with pytest.raises(AttributeError):
        greet._func
    with pytest.raises(AttributeError):
        env.globals['stub']._mapping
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
    return make_stub_templating(modules={}, debug=True)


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
    with pytest.raises(ValueError, match='chave não-string'):
        asyncio.run(templating.render('plain.html', {1: 'x'}))


def test_validation_skipped_without_debug():
    templating = make_stub_templating()
    templating.loader.cache['obj.html'] = '{{ user }}'
    html = asyncio.run(templating.render('obj.html', {'user': object()}))
    assert html  # sem debug, objeto passa sem validação


def test_frozen_function_validates_args_in_debug():
    from logos_web.templating.frozen import FrozenFunction
    fn = FrozenFunction(lambda x: x, debug=True)
    with pytest.raises(ValueError, match='args\[0\]'):
        fn(object())
    with pytest.raises(ValueError, match='kwargs\[x\]'):
        fn(x={1: 'a'})


def test_frozen_function_validates_return_in_debug():
    from logos_web.templating.frozen import FrozenFunction
    fn = FrozenFunction(lambda: object(), debug=True)
    with pytest.raises(ValueError, match='retorno'):
        fn()


def test_frozen_function_async_return_validated_after_await():
    from logos_web.templating.frozen import FrozenFunction

    async def now():
        return '2024'

    async def bad():
        return object()

    assert asyncio.run(FrozenFunction(now, debug=True)()) == '2024'
    with pytest.raises(ValueError, match='retorno'):
        asyncio.run(FrozenFunction(bad, debug=True)())


def test_frozen_function_skips_validation_without_debug():
    from logos_web.templating.frozen import FrozenFunction
    fn = FrozenFunction(lambda x: x, debug=False)
    assert fn(object()) is not None


def test_debug_templating_wires_validation_into_functions():
    from logos_web.templating.mixin import TemplateModuleMixin
    class M(TemplateModuleMixin):
        context = make_ctx({})
    m = M()
    greet = m.make_globals({'stub': StubTemplateModule()}, debug=True)['stub'].greet
    with pytest.raises(ValueError, match='args\[0\]'):
        greet(object())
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


def test_decorator_transform_method_passes_basic_types_through():
    from logos_web.templating.decorator import ContextTransformingTemplating
    t = ContextTransformingTemplating(make_stub_templating())
    assert t.transform('x') == 'x'
    assert t.transform(42) == 42
    assert t.transform(None) is None
    assert t.transform({'a': 1}) == {'a': 1}
    assert t.transform([1, 'x']) == [1, 'x']


def test_decorator_transforms_nested_objects():
    from logos_web.templating.decorator import ContextTransformingTemplating
    inner = make_stub_templating()
    inner.loader.cache['nested.html'] = '{{ itens[0].name }}'
    templating = ContextTransformingTemplating(inner)
    html = asyncio.run(templating.render('nested.html', {'itens': [User('bob', 25)]}))
    assert 'bob' in html


def test_decorator_allows_object_in_debug_mode():
    from logos_web.templating.decorator import ContextTransformingTemplating
    inner = make_stub_templating(modules={}, debug=True)
    inner.loader.cache['user.html'] = '{{ user.name }}'
    templating = ContextTransformingTemplating(inner)
    html = asyncio.run(templating.render('user.html', {'user': User('ana', 30)}))
    assert 'ana' in html


def test_decorator_custom_transform():
    from logos_web.templating.decorator import ContextTransformingTemplating
    inner = make_stub_templating()
    inner.loader.cache['obj.html'] = '{{ obj }}'
    templating = ContextTransformingTemplating(inner, transform=lambda v: 'custom')
    html = asyncio.run(templating.render('obj.html', {'obj': User('ana', 30)}))
    assert 'custom' in html


def test_decorator_validates_after_transform():
    """Se o transform deixar um tipo não seguro, o decorator rejeita antes do Jinja2."""
    from logos_web.templating.decorator import ContextTransformingTemplating
    inner = make_stub_templating()
    inner.loader.cache['obj.html'] = '{{ obj }}'
    # transform que não trata objeto — devolve cru
    templating = ContextTransformingTemplating(inner, transform=lambda v: v, validate=True)
    with pytest.raises(ValueError, match='context.obj'):
        asyncio.run(templating.render('obj.html', {'obj': object()}))


def test_decorator_validation_can_be_disabled():
    from logos_web.templating.decorator import ContextTransformingTemplating
    inner = make_stub_templating()
    inner.loader.cache['obj.html'] = 'ok'
    templating = ContextTransformingTemplating(inner, transform=lambda v: 'x', validate=False)
    html = asyncio.run(templating.render('obj.html', {'obj': object()}))
    assert 'ok' in html


def test_decorator_validates_nested_path_after_transform():
    from logos_web.templating.decorator import ContextTransformingTemplating
    inner = make_stub_templating()
    inner.loader.cache['nested.html'] = 'ok'
    templating = ContextTransformingTemplating(inner, transform=lambda v: v, validate=True)
    with pytest.raises(ValueError, match=r'context.itens\[0\]'):
        asyncio.run(templating.render('nested.html', {'itens': [object()]}))


def test_modules_resolved_from_cdi_context():
    """Módulos registrados no contexto CDI viram global no template."""
    templating = make_stub_templating()
    templating.loader.cache['req.html'] = '{{ req.greet("cdi") }}'
    templating.env_service.modules = {'req': StubTemplateModule(), 'stub': StubTemplateModule()}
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
    templating.env_service.modules = {'stub': StubTemplateModule(), 'req': StubTemplateModule()}
    html = asyncio.run(templating.render('req.html', {}))
    assert 'ola x' in html


def test_extra_modules_reserved_name_rejected():
    templating = make_stub_templating()
    templating.env_service.modules = {'stub': StubTemplateModule()}
    with pytest.raises(ValueError, match="stub"):
        asyncio.run(templating.render('plain.html', {'stub': {}}))


def make_tracking_templating() -> AccessTrackingTemplating:
    inner = make_stub_templating(modules={})
    templating = AccessTrackingTemplating(inner)
    templating.loader = inner.loader
    return templating


def test_render_tracked_records_used_scalar():
    templating = make_tracking_templating()
    templating.loader.cache['scalar.html'] = 'ola {{ nome }}'
    html, paths = asyncio.run(templating.render_tracked('scalar.html', {'nome': 'mundo', 'nao_usado': 'x'}))
    assert html == 'ola mundo'
    assert 'context.nome' in paths
    assert 'context.nao_usado' not in paths


def test_render_tracked_records_nested_paths():
    templating = make_tracking_templating()
    templating.loader.cache['nested.html'] = '{{ user.nome }}'
    _, paths = asyncio.run(templating.render_tracked('nested.html', {'user': {'nome': 'eli', 'senha': '123'}}))
    assert 'context.user.nome' in paths
    assert 'context.user.senha' not in paths


def test_render_tracked_records_iteration_and_condition():
    templating = make_tracking_templating()
    templating.loader.cache['loop.html'] = '{% if itens %}{% for item in itens %}{{ item }}{% endfor %}{% endif %}'
    html, paths = asyncio.run(templating.render_tracked('loop.html', {'itens': ['a', 'b']}))
    assert html == 'ab'
    assert 'context.itens' in paths
    assert "context.itens[0]" in paths
    assert "context.itens[1]" in paths


def test_render_keeps_contract():
    templating = make_tracking_templating()
    templating.loader.cache['plain2.html'] = 'valor {{ n }}'
    html = asyncio.run(templating.render('plain2.html', {'n': 42}))
    assert html == 'valor 42'


def test_render_tracked_records_comparison():
    templating = make_tracking_templating()
    templating.loader.cache['cmp.html'] = '{% if total > 10 %}alto{% else %}baixo{% endif %}'
    html, paths = asyncio.run(templating.render_tracked('cmp.html', {'total': 20}))
    assert html == 'alto'
    assert 'context.total' in paths


def test_resolve_path_walks_recorded_paths():
    context = {'user': {'nome': 'eli'}, 'itens': [{'id': 1}, {'id': 2}]}
    assert resolve_path(context, 'context.user.nome') == 'eli'
    assert resolve_path(context, 'context.itens[1].id') == 2
    with pytest.raises(ValueError):
        resolve_path(context, 'fora.user')


def test_resolve_path_missing_key_raises():
    context = {'user': {}}
    with pytest.raises(KeyError):
        resolve_path(context, 'context.user.nome')
