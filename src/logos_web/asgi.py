from os import environ
from sys import path as PATH
from importlib import import_module
from pathlib import Path


def _find_project_root(path: Path) -> Path:
    if (path / 'pyproject.toml').exists():
        return path
    if path.parent == path:
        return path
    return _find_project_root(path.parent)


PATH.append(str(_find_project_root(Path.cwd())))

module_url, app_var = environ.get('LOGOS_APP_URL', 'main:app').rsplit(':', 1)
container = getattr(import_module(module_url), app_var)

app = container.get('web.server')
