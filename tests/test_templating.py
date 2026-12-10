from datetime import datetime
from typing import Callable, Mapping

import pytest
from starlette.testclient import TestClient

from logos_cdi.application import Application
from logos_cdi.container import Container
from logos_cdi.resources import Service
from logos_cli import CLIModule
from logos_web import WebModule
from logos_web.abstract import AbstractTemplateModule
from logos_web.templating import WebTemplateModule, Jinja2Templating, FrozenNamespace, TemplateLoader


def make_client(extra: Container = None):
    app = Application(modules=[CLIModule(), WebModule()])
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


def make_stub_templating() -> Jinja2Templating:
    class StubLoader(TemplateLoader):
        def __init__(self, templates: dict[str, str]):
            super().__init__(loaders={})
            self.cache = templates

        async def load(self) -> Mapping[str, str]:
            return self.cache

    return Jinja2Templating(
        loader=StubLoader({
            'ola.html': 'ola {{ modules.stub.greet("mundo") }} {{ modules.stub.now() }}',
            'plain.html': 'sem funcoes',
        }),
        modules={'stub': StubTemplateModule()},
    )


def test_group_exposes_module_as_template_global():
    templating = make_stub_templating()
    html = __import__('asyncio').run(templating.render('ola.html', {}))
    assert 'ola mundo' in html
    assert '2024' in html


def test_template_module_registered_via_convention():
    app = Application(modules=[CLIModule(), WebModule()])
    assert isinstance(app.get('web.template_module:web'), WebTemplateModule)


def test_external_module_contributes_separate_global():
    extra = Container({
        'web.template_module:stub': Service('tests.test_templating.StubTemplateModule', {}),
    })
    response = make_client(extra=extra).get('/')
    assert response.status_code == 200
    assert '<title>logos' in response.text


def test_default_web_module_year_function_renders():
    html = make_client().get('/').text
    assert str(datetime.now().year) in html


def test_template_without_functions_still_renders():
    templating = Jinja2Templating(loader=make_stub_templating().loader, modules={})
    html = __import__('asyncio').run(templating.render('plain.html', {}))
    assert 'sem funcoes' in html


def test_modules_global_is_read_only():
    templating = make_stub_templating()
    __import__('asyncio').run(templating.render('plain.html', {}))
    modules = templating.env.globals['modules']
    assert isinstance(modules, FrozenNamespace)
    with pytest.raises(AttributeError):
        modules.stub = 'x'
    with pytest.raises(AttributeError):
        modules.stub.greet = 'x'
    with pytest.raises(AttributeError):
        modules.inexistente


def test_template_functions_are_read_only():
    templating = make_stub_templating()
    __import__('asyncio').run(templating.render('plain.html', {}))
    greet = templating.env.globals['modules'].stub.greet
    assert greet('mundo') == 'ola mundo'
    with pytest.raises(AttributeError):
        greet.atributo = 'x'
    with pytest.raises(AttributeError):
        greet.__globals__
    with pytest.raises(AttributeError):
        greet._func
    with pytest.raises(AttributeError):
        templating.env.globals['modules']._mapping
    with pytest.raises(AttributeError):
        del greet.atributo


def test_sandbox_blocks_dunder_traversal():
    templating = make_stub_templating()
    templating.loader.cache['traversal.html'] = '{{ modules.stub.greet.__class__.__call__.__func__.__globals__ }}'
    with pytest.raises(Exception):
        __import__('asyncio').run(templating.render('traversal.html', {}))


def test_sandbox_blocks_attribute_assignment():
    templating = make_stub_templating()
    templating.loader.cache['assign.html'] = '{% set modules.stub.greet = 1 %}'
    with pytest.raises(Exception):
        __import__('asyncio').run(templating.render('assign.html', {}))


def test_sandbox_environment_is_used():
    from jinja2.sandbox import SandboxedEnvironment
    templating = make_stub_templating()
    __import__('asyncio').run(templating.render('plain.html', {}))
    assert isinstance(templating.env, SandboxedEnvironment)


def test_autoescape_escapes_context_values():
    templating = make_stub_templating()
    templating.loader.cache['esc.html'] = '{{ nome }}'
    html = __import__('asyncio').run(templating.render('esc.html', {'nome': '<script>alert(1)</script>'}))
    assert '<script>' not in html
    assert '&lt;script&gt;' in html


def test_autoescape_respects_markup():
    from markupsafe import Markup
    templating = make_stub_templating()
    templating.loader.cache['markup.html'] = '{{ html_seguro }}'
    html = __import__('asyncio').run(templating.render('markup.html', {'html_seguro': Markup('<b>ok</b>')}))
    assert '<b>ok</b>' in html


def make_debug_templating() -> Jinja2Templating:
    templating = Jinja2Templating(loader=make_stub_templating().loader, modules={}, debug=True)
    return templating


def test_debug_validation_rejects_object_in_context():
    templating = make_debug_templating()
    templating.loader.cache['obj.html'] = '{{ user }}'
    with pytest.raises(ValueError, match='context.user'):
        __import__('asyncio').run(templating.render('obj.html', {'user': object()}))


def test_debug_validation_rejects_nested_object_with_path():
    templating = make_debug_templating()
    templating.loader.cache['nested.html'] = '{{ itens[0].dono }}'
    with pytest.raises(ValueError, match=r'context.itens\[0\].dono'):
        __import__('asyncio').run(templating.render('nested.html', {'itens': [{'dono': object()}]}))


def test_debug_validation_accepts_basic_types_and_markup():
    from markupsafe import Markup
    templating = make_debug_templating()
    templating.loader.cache['ok.html'] = '{{ a }} {{ l[0] }} {{ m }}'
    html = __import__('asyncio').run(templating.render('ok.html', {
        'a': 1, 'l': ['x', 2.0, True, None], 'm': Markup('<b>fixo</b>'),
    }))
    assert '1' in html


def test_debug_validation_rejects_non_string_key():
    templating = make_debug_templating()
    with pytest.raises(ValueError, match='chave não-string'):
        __import__('asyncio').run(templating.render('plain.html', {1: 'x'}))


def test_validation_skipped_without_debug():
    templating = make_stub_templating()
    templating.loader.cache['obj.html'] = '{{ user }}'
    html = __import__('asyncio').run(templating.render('obj.html', {'user': object()}))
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

    assert __import__('asyncio').run(FrozenFunction(now, debug=True)()) == '2024'
    with pytest.raises(ValueError, match='retorno'):
        __import__('asyncio').run(FrozenFunction(bad, debug=True)())


def test_frozen_function_skips_validation_without_debug():
    from logos_web.templating.frozen import FrozenFunction
    fn = FrozenFunction(lambda x: x, debug=False)
    assert fn(object()) is not None


def test_debug_templating_wires_validation_into_functions():
    templating = Jinja2Templating(
        loader=make_stub_templating().loader,
        modules={'stub': StubTemplateModule()},
        debug=True,
    )
    greet = templating.make_globals()['stub'].greet
    with pytest.raises(ValueError, match='args\[0\]'):
        greet(object())
    assert greet('mundo') == 'ola mundo'


def test_strict_undefined_raises_on_missing_variable():
    templating = make_stub_templating()
    templating.loader.cache['typo.html'] = '{{ nome }}'
    with pytest.raises(__import__('jinja2').UndefinedError):
        __import__('asyncio').run(templating.render('typo.html', {}))


def test_unsafe_filters_are_removed():
    templating = make_stub_templating()
    templating.loader.cache['inj.html'] = '{{ user | safe }}'
    with pytest.raises(Exception):
        __import__('asyncio').run(templating.render('inj.html', {'user': '<script>'}))
    __import__('asyncio').run(templating.render('plain.html', {}))
    for removed in ('safe', 'xmlattr', 'urlize'):
        assert removed not in templating.env.filters


def test_user_template_cannot_inject_html():
    templating = make_stub_templating()
    templating.loader.cache['user.html'] = '{{ user }} {{ user | upper }} {{ user | replace("x", "y") }}'
    html = __import__('asyncio').run(templating.render('user.html', {'user': '<script>alert(1)</script>'}))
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
        __import__('asyncio').run(templating.render('loop.html', {}))


def test_render_rejects_modules_in_context():
    templating = make_stub_templating()
    with pytest.raises(ValueError, match="modules"):
        __import__('asyncio').run(templating.render('plain.html', {'modules': {}}))


def test_template_context_still_works():
    templating = make_stub_templating()
    templating.loader.cache['nome.html'] = 'ola {{ nome }}'
    html = __import__('asyncio').run(templating.render('nome.html', {'nome': 'logos'}))
    assert 'ola logos' in html
