from logos_cdi.references import Call



class NextMiddlewareReference(Call):

    def __init__(self, resolver: str = 'web.middleware_resolver'):
        super().__init__(resolver, 'next', {})



