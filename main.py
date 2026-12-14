from logos_cdi.application import Application
from logos_cli import CLIModule
from logos_web import WebModule

app = Application(
    modules=[
        CLIModule(),
        WebModule(
            debug=False,
            middlewares=[
                "web.middleware.logging",
            ]
        ),
    ]
)
