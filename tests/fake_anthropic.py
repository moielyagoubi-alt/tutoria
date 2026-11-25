"""Faux module « anthropic » : uniquement la hiérarchie des exceptions, sans aucun accès réseau.

Il n'est utilisé que si le vrai SDK n'est pas installé (voir tests/support.py).
"""


class AnthropicError(Exception):
    pass


class APIError(AnthropicError):
    pass


class APIStatusError(APIError):
    status_code = None


class APIConnectionError(APIError):
    pass


class APITimeoutError(APIConnectionError):
    pass


class BadRequestError(APIStatusError):
    pass


class AuthenticationError(APIStatusError):
    pass


class PermissionDeniedError(APIStatusError):
    pass


class NotFoundError(APIStatusError):
    pass


class RateLimitError(APIStatusError):
    pass


class InternalServerError(APIStatusError):
    pass


class Anthropic:
    def __init__(self, *args, **kwargs):
        raise RuntimeError("Le faux SDK ne se connecte jamais à Internet : injectez un FakeClient.")
