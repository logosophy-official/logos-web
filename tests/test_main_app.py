import os
os.environ['LOGOS_DEBUG'] = 'True'

from main import app as application


def test_global_env_modules_and_request_wiring():
    import asyncio
    from logos_web.templating.functions import WebTemplateModule

    base = application.get('web.environment.application')
    env = asyncio.run(base.get_env())
    assert 'range' in env.globals

    # o Group de módulos resolve no contexto em que o templating é criado
    templating = application.get('web.templating.inner')
    web_module = templating.modules['web']
    if isinstance(web_module, WebTemplateModule):
        print('templating do módulo web:', type(web_module.templating).__name__)
        print('request dele:', web_module.templating.request)


def test_request_level_templating_has_request():
    import asyncio
    from starlette.requests import Request
    from logos_cdi.container import Container
    from logos_cdi.resources import Parameter
    from logos_web.templating.decorator import RequestDataTemplating

    fake_request = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [], 'query_string': b''})
    req_ctx = application.get('web.router').context.nested(Container({'web.request': Parameter(fake_request)}))
    templating = req_ctx.get('web.templating')
    assert isinstance(templating, RequestDataTemplating)
    assert templating.request is fake_request
