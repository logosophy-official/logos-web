from logos_cdi.application import Application

from logos_cli import CLIModule
from logos_web import LogosWebModule

app = Application(
    modules=[
        CLIModule(),
        LogosWebModule(),
    ]
)
