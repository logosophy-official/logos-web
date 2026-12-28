from typing import Any, Mapping

from logos_web.abstract import AbstractTemplateModule
from logos_web.templating.frozen import FrozenFunction, FrozenNamespace


class TemplateModuleMixin:

    def make_globals(self, modules: Mapping[str, AbstractTemplateModule]) -> dict[str, Any]:
        return {
            name: FrozenNamespace({
                fn_name: FrozenFunction(fn)
                for fn_name, fn in module.define_functions().items()
            })
            for name, module in modules.items()
        }
