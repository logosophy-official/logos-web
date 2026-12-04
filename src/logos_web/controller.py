from starlette.requests import Request
from starlette.responses import HTMLResponse

from logos_web.abstract import AbstractTemplating


class HomeController:
    """Serve a home page renderizada via Jinja2 (@web:home.html)."""

    def __init__(self, templating: AbstractTemplating):
        self.templating = templating

    async def index(self, request: Request) -> HTMLResponse:
        return await self.templating.render_response('@web:home.html', {})
