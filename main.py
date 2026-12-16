from logos_cdi.application import Application
from logos_cli import CLIModule
from logos_web import WebModule
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s: %(message)s',
)

app = Application(
    modules=[
        CLIModule(),
        WebModule(
            middlewares=[
                "web.middleware.exception",
                "web.middleware.logging",
            ]
        ),
    ]
)
