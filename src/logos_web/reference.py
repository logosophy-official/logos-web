from logos_cdi.abstract import AbstractReference
from logos_cdi.references import Call



class NextMiddlewareReference(Call):

    def __init__(self, resolver: str = 'web.middleware_resolver'):
        super().__init__(resolver, 'next', {})


class OptionalReference(AbstractReference):
    """Resolve o recurso se ele existir no contexto; None caso contrário."""

    def __init__(self, resource_name: str):
        super().__init__()
        self.resource_name = resource_name

    def get(self, context, name: str):
        if not context.has(self.resource_name, context):
            return None
        return context.get(self.resource_name, context)



